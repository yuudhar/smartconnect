import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from accesos.models import Autorizacion, Rol
from viviendas.models import Vivienda

from .models import Credencial, Persona


def dv_rut(numero: str) -> str:
    suma, factor = 0, 2
    for d in reversed(numero):
        suma += int(d) * factor
        factor = 2 if factor == 7 else factor + 1
    dv = 11 - suma % 11
    return "0" if dv == 11 else "K" if dv == 10 else str(dv)


def normalizar_rut(value, excluir_pk=None):
    """Acepta 12345678-5 o 12.345.678-5 y lo devuelve con puntos; valida el dígito verificador y que no se repita."""
    limpio = value.replace(".", "").replace(" ", "").upper()
    m = re.fullmatch(r"(\d{7,8})-([\dK])", limpio)
    if not m:
        raise serializers.ValidationError("Formato inválido. Usa 12345678-5 o 12.345.678-5.")
    numero, dv = m.groups()
    if dv_rut(numero) != dv:
        raise serializers.ValidationError("El dígito verificador no corresponde.")
    formateado = f"{int(numero):,}".replace(",", ".") + f"-{dv}"
    qs = Persona.objects.filter(rut=formateado)
    if excluir_pk:
        qs = qs.exclude(pk=excluir_pk)
    if qs.exists():
        raise serializers.ValidationError("Ya existe una persona con este RUT.")
    return formateado


MINIMO_NOMBRE = 3   # nombres de al menos 3 caracteres (también lo exige el modelo)


def texto_obligatorio(value):
    value = value.strip()
    if not value:
        raise serializers.ValidationError("No puede estar vacío.")
    if len(value) < MINIMO_NOMBRE:
        raise serializers.ValidationError(f"Debe tener al menos {MINIMO_NOMBRE} caracteres.")
    return value


class PersonaSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="usuario.username", read_only=True, default=None,
                                     help_text="Cuenta de login, si tiene.")
    vinculos = serializers.SerializerMethodField(help_text="Viviendas o terrenos con los que se relaciona y su rol.")

    class Meta:
        model = Persona
        fields = ("id", "rut", "nombres", "apellidos", "email", "telefono", "activo", "documento_verificado",
                  "username", "creado_en", "vinculos")
        read_only_fields = ("creado_en",)

    def get_vinculos(self, obj):
        return [
            {
                "rol": a.rol.nombre,
                "terreno": a.terreno.nombre,
                "vivienda": a.vivienda.codigo if a.vivienda else None,
                "vigente": a.vigente(),
                "pendiente": es_solicitud(a),
            }
            for a in obj.autorizaciones.all()
        ]

    def validate_rut(self, value):
        return normalizar_rut(value, self.instance.pk if self.instance else None)

    def validate_nombres(self, value):
        return texto_obligatorio(value)

    def validate_apellidos(self, value):
        return texto_obligatorio(value)

    def validate_email(self, value):
        return value.lower()


def es_solicitud(autorizacion):
    """Una solicitud de registro es una autorización inactiva que nadie ha otorgado todavía."""
    return not autorizacion.activa and autorizacion.otorgada_por_id is None and autorizacion.vivienda_id is not None


# ---------------------------------------------------------------- cuentas nuevas (registro y llaves)


class CuentaNuevaSerializer(serializers.Serializer):
    """Datos para crear a la vez la cuenta de login (User) y la Persona. Lo usan el registro y las llaves."""

    username = serializers.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    password = serializers.CharField(write_only=True, style={"input_type": "password"},
                                     help_text="Mínimo 8 caracteres, no solo números ni demasiado común.")
    rut = serializers.CharField(max_length=12)
    nombres = serializers.CharField(max_length=80)
    apellidos = serializers.CharField(max_length=80)
    email = serializers.EmailField(max_length=254)
    telefono = serializers.CharField(max_length=20, required=False, allow_blank=True, allow_null=True)

    def validate_username(self, value):
        if get_user_model().objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("Ese nombre de usuario ya está ocupado.")
        return value

    def validate_rut(self, value):
        return normalizar_rut(value)

    def validate_nombres(self, value):
        return texto_obligatorio(value)

    def validate_apellidos(self, value):
        return texto_obligatorio(value)

    def validate_email(self, value):
        value = value.lower()
        if Persona.objects.filter(email=value).exists() or get_user_model().objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Ya existe una cuenta con este email.")
        return value

    def validar_clave(self, attrs):
        usuario = get_user_model()(username=attrs["username"], email=attrs["email"],
                                   first_name=attrs["nombres"], last_name=attrs["apellidos"])
        try:
            validate_password(attrs["password"], user=usuario)
        except DjangoValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)})

    def crear_cuenta(self, datos, activa):
        """Crea User + Persona. activa=False deja la cuenta pendiente (no puede hacer login)."""
        user = get_user_model().objects.create_user(
            username=datos["username"], email=datos["email"], password=datos["password"],
            first_name=datos["nombres"], last_name=datos["apellidos"], is_active=activa)
        persona = Persona(rut=datos["rut"], nombres=datos["nombres"], apellidos=datos["apellidos"],
                          email=datos["email"], telefono=datos.get("telefono") or None,
                          activo=activa, documento_verificado=False, usuario=user)
        persona.full_clean()
        persona.save()
        return persona


def hay_propietario_admin(vivienda, excluir_pk=None):
    """La vivienda ya tiene un propietario administrador vigente."""
    hoy = timezone.localdate()
    qs = (Autorizacion.objects.filter(vivienda=vivienda, activa=True, rol__puede_otorgar=True, fecha_inicio__lte=hoy)
          .filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)))
    if excluir_pk:
        qs = qs.exclude(pk=excluir_pk)
    return qs.exists()


class RegistroSerializer(CuentaNuevaSerializer):
    """Registro público (sin token): crea la cuenta DESACTIVADA y una solicitud para la vivienda indicada.

    El administrador de ese terreno verifica el documento y la activa en /api/personas/{id}/activar/.
    """

    vivienda = serializers.SlugRelatedField(
        slug_field="codigo", queryset=Vivienda.objects.filter(activa=True),
        help_text="Código de la vivienda, ej. LR-A-102 o EB-C-07.")
    rol = serializers.SlugRelatedField(
        slug_field="nombre", queryset=Rol.objects.filter(ambito=Rol.Ambito.VIVIENDA).exclude(nombre="invitado"),
        help_text="propietario_admin, propietario, arrendatario o residente.")

    def validate(self, attrs):
        self.validar_clave(attrs)
        if attrs["rol"].puede_otorgar and hay_propietario_admin(attrs["vivienda"]):
            raise serializers.ValidationError(
                {"rol": "Esa vivienda ya tiene un propietario administrador. Elige otro rol."})
        return attrs

    def create(self, validated_data):
        vivienda, rol = validated_data["vivienda"], validated_data["rol"]
        with transaction.atomic():
            persona = self.crear_cuenta(validated_data, activa=False)
            solicitud = Autorizacion(persona=persona, terreno=vivienda.terreno, vivienda=vivienda, rol=rol,
                                     otorgada_por=None, activa=False)
            solicitud.full_clean()
            solicitud.save()
        self.solicitud = solicitud
        return persona

    def to_representation(self, persona):
        s = self.solicitud
        return {
            "id": persona.pk, "username": persona.usuario.username, "rut": persona.rut,
            "nombres": persona.nombres, "apellidos": persona.apellidos, "email": persona.email,
            "activo": persona.activo, "documento_verificado": persona.documento_verificado,
            "solicitud": {"id": s.pk, "vivienda": s.vivienda.codigo, "terreno": s.terreno.nombre, "rol": s.rol.nombre},
            "mensaje": (f"Cuenta creada y pendiente. El administrador de {s.terreno.nombre} debe verificar "
                        "tu documento y activarla; mientras tanto no puedes iniciar sesión."),
        }


class CredencialSerializer(serializers.ModelSerializer):
    """Credencial RFID: UID único (hexadecimal, se guarda en mayúsculas), titular, tipo y estado.

    Al modificar solo cambian el estado y el tipo: el UID y el titular no se reasignan (se emite otra).
    """

    persona_nombre = serializers.StringRelatedField(source="persona", read_only=True)
    uid = serializers.RegexField(r"^[0-9A-Fa-f]{4,32}$",
                                 error_messages={"invalid": "El UID debe ser hexadecimal (4 a 32 caracteres)."})

    class Meta:
        model = Credencial
        fields = ("id", "uid", "persona", "persona_nombre", "tipo", "estado", "fecha_emision")
        read_only_fields = ("fecha_emision",)

    def validate_uid(self, value):
        value = value.upper()
        repetida = Credencial.objects.filter(uid=value)
        if self.instance is not None:
            repetida = repetida.exclude(pk=self.instance.pk)
        if repetida.exists():
            raise serializers.ValidationError("Ya existe una credencial con este UID.")
        return value

    def validate(self, attrs):
        if self.instance is not None:
            for campo in ("uid", "persona"):
                if campo in attrs and attrs[campo] != getattr(self.instance, campo):
                    raise serializers.ValidationError({campo: "No se cambia: emite una credencial nueva."})
        return attrs
