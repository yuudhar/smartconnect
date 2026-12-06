from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from config.permisos import (AlcanceMixin, CredencialPolitica, PersonaPolitica, es_staff, ids_terrenos_administrados,
                             persona_de)
from config.protegido import BorradoProtegidoMixin

from .models import Credencial, Persona
from .serializers import CredencialSerializer, PersonaSerializer, RegistroSerializer, hay_propietario_admin


def puntos_por_defecto(vivienda):
    """Lo normal para quien vive ahí: entradas comunes del terreno, el hall de su edificio y la puerta de su vivienda."""
    from accesos.models import PuntoAcceso
    q = Q(edificio__isnull=True, vivienda__isnull=True) | Q(vivienda=vivienda)
    if vivienda.edificio_id:
        q |= Q(edificio_id=vivienda.edificio_id)
    return list(PuntoAcceso.objects.filter(terreno_id=vivienda.terreno_id, activo=True).filter(q))


class PersonaViewSet(AlcanceMixin, BorradoProtegidoMixin, ModelViewSet):
    """CRUD de personas (requiere token JWT). Filtros: ?buscar=texto (nombre, apellido, RUT o email) y ?activo=true|false.

    Cada persona ve sus datos y los de quienes administra; el personal de SmartConnect ve todo.
    POST /api/personas/{id}/activar/     el administrador del terreno activa una cuenta registrada
    POST /api/personas/{id}/desactivar/  la desactiva (no puede hacer login ni entrar)
    """

    serializer_class = PersonaSerializer

    # Orden: ?ordering=<campo> o ?ordering=-<campo>. Sin parámetro: por id. El id desempata.
    ordering_fields = ["id", "apellidos", "nombres", "rut", "email", "creado_en"]
    ordering = ["id"]
    politica = PersonaPolitica()

    def get_queryset(self):
        qs = Persona.objects.select_related("usuario").prefetch_related(
            "autorizaciones__rol", "autorizaciones__terreno", "autorizaciones__vivienda").order_by("id")
        buscar = self.request.query_params.get("buscar")
        if buscar:
            qs = qs.filter(Q(nombres__icontains=buscar) | Q(apellidos__icontains=buscar)
                           | Q(rut__icontains=buscar) | Q(email__icontains=buscar))
        activo = self.request.query_params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        return self.limitar_alcance(qs)

    def perform_update(self, serializer):
        super().perform_update(serializer)
        persona = serializer.instance
        if persona.usuario_id and persona.usuario.is_active != persona.activo:   # el personal cambió 'activo'
            persona.usuario.is_active = persona.activo
            persona.usuario.save(update_fields=["is_active"])

    def _respuesta(self, persona):
        return Response(self.get_serializer(self.get_queryset().model.objects.get(pk=persona.pk)).data)

    @action(detail=True, methods=["post"])
    def activar(self, request, pk=None):
        """Activa la cuenta y aprueba su solicitud de vivienda. Body opcional: {"puntos_acceso": [ids]}.

        Sin puntos_acceso se le dan las entradas comunes del terreno, el hall de su edificio y su puerta.
        """
        persona = self.get_object()
        if not self.politica.puede_activar(request.user, persona):
            raise PermissionDenied("Solo el administrador del terreno donde pidió vivienda (o el personal) puede activarla.")
        if persona.activo:
            return Response({"detail": "La persona ya está activa."}, status=status.HTTP_400_BAD_REQUEST)
        if not persona.documento_verificado:
            return Response({"documento_verificado": "Primero verifica su documento: PATCH con documento_verificado = true."},
                            status=status.HTTP_400_BAD_REQUEST)
        ids_pedidos = request.data.get("puntos_acceso")
        if ids_pedidos is not None and (not isinstance(ids_pedidos, list)
                                        or not all(isinstance(i, int) for i in ids_pedidos)):
            return Response({"puntos_acceso": "Debe ser una lista de ids."}, status=status.HTTP_400_BAD_REQUEST)

        from accesos.models import AutorizacionPunto, PuntoAcceso
        solicitudes = persona.autorizaciones.filter(activa=False, otorgada_por__isnull=True, vivienda__isnull=False)
        if not es_staff(request.user):
            solicitudes = solicitudes.filter(terreno_id__in=ids_terrenos_administrados(request.user))
        primera_vez = persona.usuario_id is not None and persona.usuario.last_login is None
        if not primera_vez:
            solicitudes = solicitudes.none()   # una reactivación no revive asignaciones revocadas

        try:
            with transaction.atomic():
                for s in solicitudes.select_related("vivienda", "rol"):
                    if s.rol.puede_otorgar and hay_propietario_admin(s.vivienda, excluir_pk=s.pk):
                        raise serializers.ValidationError(
                            {"rol": f"{s.vivienda.codigo} ya tiene un propietario administrador."})
                    if ids_pedidos is None:
                        puntos = puntos_por_defecto(s.vivienda)
                    else:
                        puntos = list(PuntoAcceso.objects.filter(pk__in=ids_pedidos))
                        if len(puntos) != len(set(ids_pedidos)):
                            raise serializers.ValidationError({"puntos_acceso": "Algún punto de acceso no existe."})
                    s.activa, s.otorgada_por, s.fecha_inicio = True, persona_de(request.user), timezone.localdate()
                    s.full_clean()
                    s.save()
                    for punto in puntos:
                        ap = AutorizacionPunto(autorizacion=s, punto_acceso=punto)
                        try:
                            ap.full_clean()
                        except Exception as e:
                            raise serializers.ValidationError({"puntos_acceso": f"'{punto.nombre}': {' '.join(e.messages)}"})
                        ap.save()
                persona.activo = True
                persona.save(update_fields=["activo"])
                if persona.usuario_id:
                    persona.usuario.is_active = True
                    persona.usuario.save(update_fields=["is_active"])
        except serializers.ValidationError as e:
            return Response(e.detail, status=status.HTTP_400_BAD_REQUEST)
        return self._respuesta(persona)

    @action(detail=True, methods=["post"])
    def desactivar(self, request, pk=None):
        """Desactiva la persona y su cuenta: no puede hacer login ni pasar por ningún punto. Sus asignaciones quedan."""
        persona = self.get_object()
        motivo = self.politica.motivo_para_no_desactivar(request.user, persona)
        if motivo:
            raise PermissionDenied(motivo)
        if not persona.activo:
            return Response({"detail": "La persona ya está desactivada."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            persona.activo = False
            persona.save(update_fields=["activo"])
            if persona.usuario_id:
                persona.usuario.is_active = False
                persona.usuario.save(update_fields=["is_active"])
        return self._respuesta(persona)


class RegistroView(generics.CreateAPIView):
    """POST /api/registro/ (sin token): una persona crea su cuenta pidiendo una vivienda.

    La cuenta queda desactivada hasta que el administrador del terreno verifique su documento y la active.
    """

    serializer_class = RegistroSerializer
    permission_classes = [AllowAny]
    authentication_classes = []


class CredencialViewSet(AlcanceMixin, ModelViewSet):
    """Credenciales RFID (requiere token JWT). Sin DELETE: una credencial con historial se bloquea, no se borra.

    Emite y bloquea el administrador del terreno del titular (o el personal); el titular y el operador consultan.
    Filtros: ?persona=<id>, ?estado=activa|bloqueada|perdida, ?uid=texto. Orden: ?ordering=uid|estado|fecha_emision|id.
    """

    serializer_class = CredencialSerializer
    politica = CredencialPolitica()
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    ordering_fields = ["id", "uid", "estado", "fecha_emision"]
    ordering = ["id"]

    def get_queryset(self):
        qs = Credencial.objects.select_related("persona")
        p = self.request.query_params
        if self.action == "list":
            if p.get("persona"):
                if not p["persona"].isdigit():
                    raise serializers.ValidationError({"persona": "Debe ser un id numérico."})
                qs = qs.filter(persona_id=int(p["persona"]))
            if p.get("estado"):
                if p["estado"] not in Credencial.Estado.values:
                    raise serializers.ValidationError({"estado": "Usa activa, bloqueada o perdida."})
                qs = qs.filter(estado=p["estado"])
            if p.get("uid"):
                qs = qs.filter(uid__icontains=p["uid"])
        return self.limitar_alcance(qs)
