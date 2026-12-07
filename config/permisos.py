"""Permisos de SmartConnect: el JWT identifica a la cuenta y estas reglas deciden qué puede hacer.

Cada cuenta (User) se vincula con una Persona (Persona.usuario). Lo que la persona puede ver o cambiar
depende de su alcance:

    personal SmartConnect  cuenta con is_staff=True: ve y administra todo.
    administrador          persona que es Terreno.administrador: administra ese terreno, sus viviendas y
                           sus puntos de acceso.
    propietario_admin      rol con puede_otorgar en una vivienda: administra las personas de esa vivienda
                           (la operación de asignar está en accesos/asignaciones) y entrega llaves.
    operador               rol "operador" (ámbito terreno): CONSULTA los maestros de ese terreno (personas,
                           viviendas, edificios, puntos de acceso, credenciales). No crea ni modifica nada.
    otras personas         solo ven lo que las vincula: sus viviendas, sus terrenos, sus puntos permitidos.

Los listados se filtran a lo permitido. Si la persona consulta o cambia un registro concreto fuera de su
alcance, la API responde 403. Sin token válido responde 401.
"""
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated

# ---------------------------------------------------------------- identidad y alcance

ROL_OPERADOR = "operador"


def es_staff(user):
    return bool(user and user.is_authenticated and user.is_staff)


def persona_de(user):
    """Persona activa vinculada a la cuenta, o None (cuenta sin persona o persona desactivada)."""
    if not user or not user.is_authenticated:
        return None
    from personas.models import Persona
    return Persona.objects.filter(usuario=user, activo=True).first()


def autorizaciones_vigentes(persona):
    """Autorizaciones activas de la persona cuyas fechas incluyen hoy."""
    from accesos.models import Autorizacion
    hoy = timezone.localdate()
    return (Autorizacion.objects.filter(persona=persona, activa=True, fecha_inicio__lte=hoy)
            .filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)))


def ids_terrenos_administrados(user):
    persona = persona_de(user)
    if not persona:
        return set()
    from viviendas.models import Terreno
    return set(Terreno.objects.filter(administrador=persona).values_list("pk", flat=True))


def ids_terrenos_operados(user):
    """Terrenos donde la persona tiene el rol operador vigente (solo consulta)."""
    persona = persona_de(user)
    if not persona:
        return set()
    return set(autorizaciones_vigentes(persona).filter(rol__nombre=ROL_OPERADOR).values_list("terreno_id", flat=True))


def ids_terrenos_consulta(user):
    """Terrenos cuyos maestros puede consultar completos: los que administra y los que opera."""
    return ids_terrenos_administrados(user) | ids_terrenos_operados(user)


def ids_terrenos_vinculados(user):
    """Terrenos que administra o donde tiene una autorización vigente (vivienda o trabajo)."""
    persona = persona_de(user)
    if not persona:
        return set()
    vinculados = set(autorizaciones_vigentes(persona).values_list("terreno_id", flat=True))
    return ids_terrenos_administrados(user) | vinculados


def ids_viviendas_vinculadas(user):
    persona = persona_de(user)
    if not persona:
        return set()
    return set(autorizaciones_vigentes(persona).filter(vivienda__isnull=False)
               .values_list("vivienda_id", flat=True))


def ids_viviendas_que_administra(user):
    """Viviendas donde la persona es propietario administrador (rol con puede_otorgar) vigente."""
    persona = persona_de(user)
    if not persona:
        return set()
    return set(autorizaciones_vigentes(persona).filter(rol__puede_otorgar=True, vivienda__isnull=False)
               .values_list("vivienda_id", flat=True))


def puede_otorgar_en(user, vivienda):
    """El solicitante es propietario administrador vigente de esa vivienda."""
    return vivienda.pk in ids_viviendas_que_administra(user)


def ids_personas_de_mis_terrenos(user):
    """Personas con algún vínculo (vigente, vencido o solicitud pendiente) en los terrenos que administra."""
    terrenos = ids_terrenos_administrados(user)
    if not terrenos:
        return set()
    from personas.models import Persona
    return set(Persona.objects.filter(autorizaciones__terreno_id__in=terrenos).values_list("pk", flat=True))


def puede_gestionar_personas(user):
    """Puede registrar personas: personal, administradores de terreno y propietarios administradores."""
    return es_staff(user) or bool(ids_terrenos_administrados(user)) or bool(ids_viviendas_que_administra(user))


# ---------------------------------------------------------------- políticas por recurso


class Politica:
    """Reglas de un recurso. Cada ViewSet usa una (atributo `politica`)."""

    def visibles(self, user, qs):
        raise NotImplementedError

    def puede_ver(self, user, obj):
        raise NotImplementedError

    def puede_modificar(self, user, obj):
        return False

    def puede_eliminar(self, user, obj):
        return False

    def puede_crear(self, user, datos=None):
        """datos=None es la comprobación previa (antes de validar); con datos es la definitiva."""
        return es_staff(user)

    def validar_cambio(self, user, obj, datos):
        """Se llama al actualizar, ya con los datos validados. Lanza PermissionDenied si no corresponde."""


class TerrenoPolitica(Politica):
    def visibles(self, user, qs):
        return qs if es_staff(user) else qs.filter(pk__in=ids_terrenos_vinculados(user))

    def puede_ver(self, user, obj):
        return es_staff(user) or obj.pk in ids_terrenos_vinculados(user)

    def puede_modificar(self, user, obj):
        return es_staff(user) or obj.pk in ids_terrenos_administrados(user)

    def puede_eliminar(self, user, obj):
        return es_staff(user)

    def validar_cambio(self, user, obj, datos):
        nuevo = datos.get("administrador")
        if nuevo is not None and nuevo.pk != obj.administrador_id and not es_staff(user):
            raise PermissionDenied("Solo el personal de SmartConnect puede cambiar el administrador de un terreno.")


class EdificioPolitica(Politica):
    """Solo lectura: se ven los edificios de los terrenos visibles."""

    def visibles(self, user, qs):
        return qs if es_staff(user) else qs.filter(terreno_id__in=ids_terrenos_vinculados(user))

    def puede_ver(self, user, obj):
        return es_staff(user) or obj.terreno_id in ids_terrenos_vinculados(user)


class _PoliticaDeTerreno(Politica):
    """Base para viviendas y puntos de acceso: los gestiona el administrador del terreno."""

    def puede_modificar(self, user, obj):
        return es_staff(user) or obj.terreno_id in ids_terrenos_administrados(user)

    puede_eliminar = puede_modificar

    def puede_crear(self, user, datos=None):
        if es_staff(user):
            return True
        if datos is None:
            return bool(ids_terrenos_administrados(user))
        return datos["terreno"].pk in ids_terrenos_administrados(user)

    def validar_cambio(self, user, obj, datos):
        nuevo = datos.get("terreno")
        if nuevo is not None and nuevo.pk != obj.terreno_id and not es_staff(user) \
                and nuevo.pk not in ids_terrenos_administrados(user):
            raise PermissionDenied("No administras el terreno al que quieres mover el registro.")


class ViviendaPolitica(_PoliticaDeTerreno):
    def visibles(self, user, qs):
        if es_staff(user):
            return qs
        return qs.filter(Q(terreno_id__in=ids_terrenos_consulta(user))
                         | Q(pk__in=ids_viviendas_vinculadas(user)))

    def puede_ver(self, user, obj):
        return (es_staff(user) or obj.terreno_id in ids_terrenos_consulta(user)
                or obj.pk in ids_viviendas_vinculadas(user))


class PuntoAccesoPolitica(_PoliticaDeTerreno):
    @staticmethod
    def _ids_permitidos(user):
        persona = persona_de(user)
        if not persona:
            return set()
        from accesos.models import AutorizacionPunto
        return set(AutorizacionPunto.objects.filter(autorizacion__in=autorizaciones_vigentes(persona))
                   .values_list("punto_acceso_id", flat=True))

    def visibles(self, user, qs):
        if es_staff(user):
            return qs
        return qs.filter(Q(terreno_id__in=ids_terrenos_consulta(user)) | Q(pk__in=self._ids_permitidos(user)))

    def puede_ver(self, user, obj):
        return (es_staff(user) or obj.terreno_id in ids_terrenos_consulta(user)
                or obj.pk in self._ids_permitidos(user))


class PersonaPolitica(Politica):
    @staticmethod
    def _ids_visibles(user):
        persona = persona_de(user)
        if not persona:
            return set()
        from personas.models import Persona
        gestionadas = Persona.objects.filter(
            Q(autorizaciones__terreno_id__in=ids_terrenos_consulta(user))
            | Q(autorizaciones__vivienda_id__in=ids_viviendas_que_administra(user))
        ).values_list("pk", flat=True)
        return {persona.pk} | set(gestionadas)

    def visibles(self, user, qs):
        return qs if es_staff(user) else qs.filter(pk__in=self._ids_visibles(user))

    def puede_ver(self, user, obj):
        return es_staff(user) or obj.pk in self._ids_visibles(user)

    @staticmethod
    def _la_administra(user, obj):
        """Es el administrador de un terreno donde esa persona tiene un vínculo (y no es ella misma)."""
        persona = persona_de(user)
        return (persona is not None and persona.pk != obj.pk
                and obj.pk in ids_personas_de_mis_terrenos(user))

    def puede_modificar(self, user, obj):
        persona = persona_de(user)
        return (es_staff(user) or (persona is not None and persona.pk == obj.pk)
                or self._la_administra(user, obj))

    def puede_eliminar(self, user, obj):
        return es_staff(user)

    def puede_crear(self, user, datos=None):
        if not puede_gestionar_personas(user):
            return False
        if datos and datos.get("documento_verificado") and not (es_staff(user) or ids_terrenos_administrados(user)):
            raise PermissionDenied("Solo el administrador de un terreno o el personal verifican documentos.")
        return True

    def validar_cambio(self, user, obj, datos):
        if es_staff(user):
            return
        if "activo" in datos and datos["activo"] != obj.activo:
            raise PermissionDenied("Para activar o desactivar a una persona usa /activar/ o /desactivar/.")
        for campo in ("rut", "documento_verificado"):
            if campo in datos and datos[campo] != getattr(obj, campo) and not self._la_administra(user, obj):
                raise PermissionDenied(
                    f"Solo el administrador de su terreno o el personal de SmartConnect pueden cambiar '{campo}'.")

    def puede_activar(self, user, obj):
        """Activar una cuenta registrada: el personal o el administrador de un terreno donde la persona pidió vivienda."""
        return es_staff(user) or self._la_administra(user, obj)

    def motivo_para_no_desactivar(self, user, obj):
        """None si puede desactivarla; si no, el motivo. El personal siempre puede."""
        if es_staff(user):
            return None
        if not self._la_administra(user, obj):
            return "No administras ningún terreno donde esta persona tenga un vínculo."
        from viviendas.models import Terreno
        if Terreno.objects.filter(administrador=obj).exists():
            return "Es administradora de un terreno: solo el personal de SmartConnect puede desactivarla."
        otros = autorizaciones_vigentes(obj).exclude(terreno_id__in=ids_terrenos_administrados(user))
        if otros.exists():
            return ("Tiene vínculos vigentes en otro terreno: desactivarla le quitaría esos accesos. "
                    "Revoca solo sus asignaciones de tu terreno.")
        return None


class AsignacionPolitica(Politica):
    """Asignaciones persona-vivienda (Autorizacion con vivienda).

    Asigna o revoca el personal de SmartConnect o el propietario administrador de ESA vivienda.
    Las ven el personal, el administrador del terreno, el propietario administrador y la propia persona.
    """

    def visibles(self, user, qs):
        if es_staff(user):
            return qs
        persona = persona_de(user)
        return qs.filter(Q(persona=persona) | Q(vivienda_id__in=ids_viviendas_que_administra(user))
                         | Q(terreno_id__in=ids_terrenos_administrados(user)))

    def puede_ver(self, user, obj):
        persona = persona_de(user)
        return (es_staff(user) or (persona is not None and obj.persona_id == persona.pk)
                or obj.vivienda_id in ids_viviendas_que_administra(user)
                or obj.terreno_id in ids_terrenos_administrados(user))

    def puede_modificar(self, user, obj):
        """Revocar. A un propietario administrador solo lo revoca el personal de SmartConnect."""
        if es_staff(user):
            return True
        return obj.vivienda_id in ids_viviendas_que_administra(user) and not obj.rol.puede_otorgar

    def puede_crear(self, user, datos=None):
        if es_staff(user):
            return True
        if datos is None:
            return bool(ids_viviendas_que_administra(user))
        return datos["vivienda"].pk in ids_viviendas_que_administra(user)


class LlavePolitica(Politica):
    """Llaves: cuentas nuevas con rol invitado que entrega el propietario administrador para SU vivienda.

    No pasan por el administrador del terreno. Las ve quien las entregó, el administrador del terreno,
    el personal y la propia persona invitada. Se revocan en /api/asignaciones/{id}/revocar/.
    """

    def visibles(self, user, qs):
        if es_staff(user):
            return qs
        persona = persona_de(user)
        if persona is None:
            return qs.none()
        return qs.filter(Q(persona=persona) | Q(vivienda_id__in=ids_viviendas_que_administra(user))
                         | Q(terreno_id__in=ids_terrenos_administrados(user)))

    def puede_ver(self, user, obj):
        return AsignacionPolitica().puede_ver(user, obj)

    def puede_crear(self, user, datos=None):
        if es_staff(user):
            return True
        if datos is None:
            return bool(ids_viviendas_que_administra(user))
        return datos["vivienda"].pk in ids_viviendas_que_administra(user)


class RegistroAccesoPolitica(Politica):
    """Intentos de acceso: cualquiera autenticado registra los suyos; nadie los edita ni los borra.

    Quién ve el historial: personal, todo · administrador del terreno, lo de sus terrenos · cada persona,
    lo suyo y el de quienes recibieron acceso de ella (sus llaves, sus arrendatarios). Ser propietario
    administrador NO da acceso a todo el historial del terreno. Un intento sin persona conocida solo lo ve
    el administrador del terreno.
    """

    def puede_crear(self, user, datos=None):
        return True     # la persona sale del token: cada uno solo registra intentos propios

    def visibles(self, user, qs):
        if es_staff(user):
            return qs
        persona = persona_de(user)
        if persona is None:
            return qs.none()
        return qs.filter(Q(persona=persona) | Q(autorizacion__otorgada_por=persona)
                         | Q(invitacion__solicitante=persona)       # los canjes de sus invitaciones
                         | Q(punto_acceso__terreno_id__in=ids_terrenos_administrados(user)))

    def puede_ver(self, user, obj):
        if es_staff(user):
            return True
        persona = persona_de(user)
        if persona is None:
            return False
        return (obj.persona_id == persona.pk
                or (obj.autorizacion is not None and obj.autorizacion.otorgada_por_id == persona.pk)
                or (obj.invitacion is not None and obj.invitacion.solicitante_id == persona.pk)
                or obj.punto_acceso.terreno_id in ids_terrenos_administrados(user))


# ---------------------------------------------------------------- piezas para los ViewSet


class CredencialPolitica(Politica):
    """Credenciales RFID (tarjeta o llavero). Una por UID, un solo titular.

    Las emite y bloquea el administrador del terreno donde el titular tiene un vínculo (o el personal).
    El operador del terreno y el propio titular solo las consultan.
    """

    @staticmethod
    def _ids_personas_consulta(user):
        terrenos = ids_terrenos_consulta(user)
        if not terrenos:
            return set()
        from personas.models import Persona
        return set(Persona.objects.filter(autorizaciones__terreno_id__in=terrenos).values_list("pk", flat=True))

    def visibles(self, user, qs):
        if es_staff(user):
            return qs
        persona = persona_de(user)
        if persona is None:
            return qs.none()
        return qs.filter(Q(persona=persona) | Q(persona_id__in=self._ids_personas_consulta(user)))

    def puede_ver(self, user, obj):
        persona = persona_de(user)
        return (es_staff(user) or (persona is not None and obj.persona_id == persona.pk)
                or obj.persona_id in self._ids_personas_consulta(user))

    def puede_modificar(self, user, obj):
        return es_staff(user) or obj.persona_id in ids_personas_de_mis_terrenos(user)

    def puede_crear(self, user, datos=None):
        if es_staff(user):
            return True
        if datos is None:
            return bool(ids_terrenos_administrados(user))
        return datos["persona"].pk in ids_personas_de_mis_terrenos(user)


class InvitacionPolitica(Politica):
    """Invitaciones QR. Las ve (con su código) solo el solicitante, el administrador del terreno y el personal:
    conocer el id no da acceso. Crea el propietario administrador que tiene ese acceso o el administrador del
    terreno. Revoca el solicitante o el administrador. La duración la ajusta solo el administrador del terreno.
    """

    def visibles(self, user, qs):
        if es_staff(user):
            return qs
        persona = persona_de(user)
        if persona is None:
            return qs.none()
        return qs.filter(Q(solicitante=persona) | Q(punto_acceso__terreno_id__in=ids_terrenos_administrados(user)))

    def es_admin_de(self, user, obj):
        return es_staff(user) or obj.punto_acceso.terreno_id in ids_terrenos_administrados(user)

    def puede_ver(self, user, obj):
        persona = persona_de(user)
        return (persona is not None and obj.solicitante_id == persona.pk) or self.es_admin_de(user, obj)

    puede_modificar = puede_ver          # revocar: el solicitante o el administrador

    def puede_crear(self, user, datos=None):
        persona = persona_de(user)
        if datos is None:
            return persona is not None
        from accesos.invitaciones import puede_invitar
        return puede_invitar(persona, datos["acceso"])


class AjusteDuracionPolitica(Politica):
    def visibles(self, user, qs):
        return qs if es_staff(user) else qs.filter(terreno_id__in=ids_terrenos_administrados(user))

    def puede_ver(self, user, obj):
        return es_staff(user) or obj.terreno_id in ids_terrenos_administrados(user)


class PermisoDeAlcance(BasePermission):
    """Aplica la política del ViewSet: crear (comprobación previa) y acceso a un registro concreto."""

    message = "No tienes permiso para realizar esta acción sobre este recurso."

    def has_permission(self, request, view):
        if getattr(view, "action", None) == "create":
            return view.politica.puede_crear(request.user, None)
        return True

    def has_object_permission(self, request, view, obj):
        politica = view.politica
        if request.method in SAFE_METHODS:
            return politica.puede_ver(request.user, obj)
        if request.method == "DELETE":
            return politica.puede_eliminar(request.user, obj)
        return politica.puede_modificar(request.user, obj)


class AlcanceMixin:
    """JWT obligatorio + alcance por terreno/vivienda. Poner antes de ModelViewSet y definir `politica`.

    - Listados: solo los registros permitidos.
    - Detalle, PUT/PATCH y DELETE de un registro fuera de alcance: 403.
    - POST: 403 si la persona no puede crear en ese terreno.
    """

    politica = None
    permission_classes = [IsAuthenticated, PermisoDeAlcance]

    def limitar_alcance(self, qs):
        """Llamar al final de get_queryset. Solo el listado se filtra: el detalle responde 403, no 404."""
        return self.politica.visibles(self.request.user, qs) if self.action == "list" else qs

    def perform_create(self, serializer):
        if not self.politica.puede_crear(self.request.user, serializer.validated_data):
            raise PermissionDenied("No tienes permiso para crear en ese terreno.")
        serializer.save()

    def perform_update(self, serializer):
        self.politica.validar_cambio(self.request.user, serializer.instance, serializer.validated_data)
        serializer.save()
