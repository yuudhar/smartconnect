from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import mixins, serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet, ModelViewSet

from datetime import date, datetime, time, timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from config.permisos import (AjusteDuracionPolitica, AlcanceMixin, AsignacionPolitica, InvitacionPolitica, LlavePolitica,
                             PuntoAccesoPolitica, RegistroAccesoPolitica, es_staff, persona_de, puede_otorgar_en)
from config.protegido import BorradoProtegidoMixin

from .autenticacion import EsLector, LectorAuthentication
from .decision import decidir_acceso_movil, decidir_acceso_uid
from .invitaciones import canjear, generar_codigo, imagen_qr, quien_invito, ultimo_ajuste
from .models import AjusteDuracion, Autorizacion, Invitacion, PuntoAcceso, RegistroAcceso
from .serializers import (AjusteDuracionSerializer, AsignacionSerializer, CanjeInvitacionSerializer, DuracionSerializer,
                          IntentoAccesoSerializer, InvitacionCreadaSerializer, InvitacionSerializer,
                          LecturaUidSerializer, LlaveSerializer, PuntoAccesoSerializer, SolicitudAccesoSerializer,
                          SolicitudInvitacionSerializer)


class PuntoAccesoViewSet(AlcanceMixin, BorradoProtegidoMixin, ModelViewSet):
    """CRUD de puntos de acceso (requiere token JWT).

    Filtros: ?terreno=<id>, ?edificio=<id>, ?vivienda=<id>, ?tipo=peatonal|vehicular|puerta,
    ?ambito=terreno|edificio|vivienda, ?activo=true|false, ?buscar=texto (nombre).
    """

    serializer_class = PuntoAccesoSerializer

    # Orden: ?ordering=<campo> o ?ordering=-<campo>. Sin parámetro: por id. El id desempata.
    ordering_fields = ["id", "nombre", "tipo", "terreno"]
    ordering = ["id"]
    politica = PuntoAccesoPolitica()

    def get_queryset(self):
        qs = PuntoAcceso.objects.select_related("terreno", "edificio", "vivienda").prefetch_related(
            "puntos_permitidos__autorizacion__persona", "puntos_permitidos__autorizacion__rol").order_by("id")
        p = self.request.query_params
        for campo in ("terreno", "edificio", "vivienda"):
            if p.get(campo, "").isdigit():
                qs = qs.filter(**{f"{campo}_id": int(p[campo])})
        if p.get("tipo") in PuntoAcceso.Tipo.values:
            qs = qs.filter(tipo=p["tipo"])
        if p.get("ambito") == "vivienda":
            qs = qs.filter(vivienda__isnull=False)
        elif p.get("ambito") == "edificio":
            qs = qs.filter(edificio__isnull=False)
        elif p.get("ambito") == "terreno":
            qs = qs.filter(edificio__isnull=True, vivienda__isnull=True)
        if p.get("activo") in ("true", "false"):
            qs = qs.filter(activo=(p["activo"] == "true"))
        if p.get("buscar"):
            qs = qs.filter(Q(nombre__icontains=p["buscar"]))
        return self.limitar_alcance(qs)

    def destroy(self, request, *args, **kwargs):
        punto = self.get_object()
        asignado = punto.puntos_permitidos.count()
        if asignado:
            return Response(
                {"detail": "No se puede eliminar: está asignado a autorizaciones. Desactívalo con PATCH (activo = false).",
                 "relacionados": ["autorizaciones"]},
                status=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)  # si tiene historial, el mixin responde 409


class AsignacionViewSet(AlcanceMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                        mixins.RetrieveModelMixin, GenericViewSet):
    """Operación del negocio: asignar una persona a una vivienda con su tipo de participación.

    POST /api/asignaciones/                 asigna (solo el propietario administrador de esa vivienda)
    GET  /api/asignaciones/                 lista las asignaciones que el solicitante puede ver
    GET  /api/asignaciones/{id}/            detalle
    POST /api/asignaciones/{id}/revocar/    termina la asignación (queda en el historial, activa = false)

    Filtros: ?vivienda=<id>, ?persona=<id>, ?rol=<nombre>, ?activa=true|false.
    No hay PUT, PATCH ni DELETE: una asignación no se edita ni se borra, se revoca.
    """

    serializer_class = AsignacionSerializer

    # Orden: ?ordering=<campo> o ?ordering=-<campo>. Sin parámetro: por id. El id desempata.
    ordering_fields = ["id", "fecha_inicio", "fecha_fin", "persona", "vivienda"]
    ordering = ["id"]
    politica = AsignacionPolitica()

    def get_queryset(self):
        qs = (Autorizacion.objects.filter(vivienda__isnull=False)
              .select_related("persona", "vivienda", "terreno", "rol", "otorgada_por")
              .prefetch_related("puntos").order_by("id"))
        p = self.request.query_params
        for campo in ("vivienda", "persona"):
            if p.get(campo, "").isdigit():
                qs = qs.filter(**{f"{campo}_id": int(p[campo])})
        if p.get("rol"):
            qs = qs.filter(rol__nombre=p["rol"])
        if p.get("activa") in ("true", "false"):
            qs = qs.filter(activa=(p["activa"] == "true"))
        return self.limitar_alcance(qs)

    @action(detail=True, methods=["post"])
    def revocar(self, request, pk=None):
        asignacion = self.get_object()
        if not asignacion.activa:
            return Response({"detail": "Esta asignación ya estaba revocada."}, status=status.HTTP_400_BAD_REQUEST)
        asignacion.activa = False
        asignacion.save(update_fields=["activa"])
        return Response(self.get_serializer(asignacion).data)


class LlaveViewSet(AlcanceMixin, mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                   GenericViewSet):
    """Llaves: el propietario administrador crea la cuenta de otra persona con acceso a SU vivienda.

    POST /api/llaves/        crea cuenta + persona (activas) + autorización con rol invitado
    GET  /api/llaves/        llaves que entregó (o las del terreno, si es administrador)
    GET  /api/llaves/{id}/   detalle
    Para quitar una llave: POST /api/asignaciones/{id}/revocar/. Sus movimientos: GET /api/intentos-acceso/.
    Filtros: ?vivienda=<id>, ?activa=true|false.
    """

    politica = LlavePolitica()

    # Orden: ?ordering=<campo> o ?ordering=-<campo>. Sin parámetro: por id. El id desempata.
    ordering_fields = ["id", "fecha_inicio", "fecha_fin", "persona", "vivienda"]
    ordering = ["id"]

    def create(self, request, *args, **kwargs):
        """La autoridad se revisa antes que los datos: a quien no es dueño no se le dice si un RUT o email existe."""
        from viviendas.models import Vivienda
        vivienda_id = str(request.data.get("vivienda", ""))
        vivienda = Vivienda.objects.filter(pk=int(vivienda_id)).first() if vivienda_id.isdigit() else None
        if vivienda and not (es_staff(request.user) or puede_otorgar_en(request.user, vivienda)):
            raise PermissionDenied("Solo el propietario administrador de esta vivienda puede entregar llaves.")
        return super().create(request, *args, **kwargs)

    def get_serializer_class(self):
        return LlaveSerializer if self.action == "create" else AsignacionSerializer

    def get_queryset(self):
        qs = (Autorizacion.objects.filter(rol__nombre="invitado", vivienda__isnull=False)
              .select_related("persona__usuario", "vivienda", "terreno", "rol", "otorgada_por")
              .prefetch_related("puntos").order_by("id"))
        p = self.request.query_params
        if p.get("vivienda", "").isdigit():
            qs = qs.filter(vivienda_id=int(p["vivienda"]))
        if p.get("activa") in ("true", "false"):
            qs = qs.filter(activa=(p["activa"] == "true"))
        return self.limitar_alcance(qs)


class IntentoAccesoViewSet(AlcanceMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                           mixins.RetrieveModelMixin, GenericViewSet):
    """Intentos de acceso: la operación que autoriza y registra, y el historial.

    POST /api/intentos-acceso/        {"acceso": 12}  → 201 con el intento (permitido o denegado)
    GET  /api/intentos-acceso/        historial paginado (10 por página), del más reciente al más antiguo
    GET  /api/intentos-acceso/{id}/   detalle
    No hay PUT, PATCH ni DELETE (405): el historial no se altera.

    Filtros del historial (se aplican DESPUÉS de limitar a lo que el usuario puede ver, así que nunca amplían
    su alcance): ?persona=<id>, ?acceso=<id>, ?resultado=permitido|denegado, ?desde=AAAA-MM-DD,
    ?hasta=AAAA-MM-DD, ?terreno=<id>, ?autorizacion=<id>, ?medio=uid|movil|qr. Página: ?page=2, ?page_size=25.
    """

    serializer_class = IntentoAccesoSerializer
    politica = RegistroAccesoPolitica()
    # Orden: sin parámetro, del más reciente al más antiguo. ?ordering=fecha para el más antiguo primero.
    ordering_fields = ["id", "fecha_hora", "resultado"]
    alias_orden = {"fecha": "fecha_hora", "acceso": "punto_acceso"}   # nombres que ve el cliente
    ordering = ["-fecha_hora", "-id"]

    def get_queryset(self):
        qs = RegistroAcceso.objects.select_related(
            "persona", "punto_acceso__terreno", "autorizacion__vivienda", "autorizacion__rol",
            "autorizacion__otorgada_por")
        qs = self.limitar_alcance(qs)                    # 1) solo lo que este usuario puede ver
        if self.action == "list":
            qs = self.filtrar(qs)                        # 2) recién ahí los filtros pedidos
        return qs                                        # 3) el orden lo aplica ?ordering= (ver `ordering`)

    def filtrar(self, qs):
        p = self.request.query_params
        for param, campo in (("persona", "persona_id"), ("acceso", "punto_acceso_id"),
                             ("terreno", "punto_acceso__terreno_id"), ("autorizacion", "autorizacion_id")):
            if p.get(param):
                if not p[param].isdigit():
                    raise ValidationError({param: "Debe ser un id numérico."})
                qs = qs.filter(**{campo: int(p[param])})
        if p.get("medio"):
            if p["medio"] not in RegistroAcceso.Medio.values:
                raise ValidationError({"medio": "Usa uid, movil o qr."})
            qs = qs.filter(medio=p["medio"])
        if p.get("resultado"):
            if p["resultado"] not in RegistroAcceso.Resultado.values:
                raise ValidationError({"resultado": "Usa permitido o denegado."})
            qs = qs.filter(resultado=p["resultado"])
        desde, hasta = self.fecha("desde"), self.fecha("hasta")
        if desde and hasta and desde > hasta:
            raise ValidationError({"desde": "No puede ser posterior a 'hasta'."})
        # Rango [00:00 de 'desde', 00:00 del día siguiente a 'hasta') en hora de Chile. Se evita fecha_hora__date
        # porque en MariaDB depende de CONVERT_TZ (tablas de zonas horarias) y, sin ellas, no devuelve nada.
        if desde:
            qs = qs.filter(fecha_hora__gte=self.inicio_del_dia(desde))
        if hasta:
            qs = qs.filter(fecha_hora__lt=self.inicio_del_dia(hasta + timedelta(days=1)))
        return qs

    @staticmethod
    def inicio_del_dia(dia):
        return timezone.make_aware(datetime.combine(dia, time.min))

    def fecha(self, param):
        valor = self.request.query_params.get(param)
        if not valor:
            return None
        try:
            return date.fromisoformat(valor)
        except ValueError:
            raise ValidationError({param: "Usa el formato AAAA-MM-DD."})

    def create(self, request, *args, **kwargs):
        # Ruta de la entrega anterior: hace lo mismo que POST /api/accesos/movil/
        return registrar_intento_movil(request)


# Campos que decide el servidor: si el cliente los manda, 400 (no se confía en ellos)
CAMPOS_DEL_SERVIDOR = {"persona", "resultado", "motivo", "fecha", "fecha_hora", "autorizacion", "medio",
                       "credencial", "uid_recibido"}


def registrar_intento_movil(request):
    """Acceso móvil: la persona sale del JWT, el cliente solo dice el acceso (y la cercanía simulada)."""
    # 1) Cuenta autenticada (JWT, si no 401) y vinculada a una persona activa
    persona = persona_de(request.user)
    if persona is None:
        raise PermissionDenied("Tu cuenta no está vinculada a una persona activa: no puede usar accesos.")
    # 2) El cliente solo dice qué acceso quiere: quién, cómo, cuándo y el resultado los decide el servidor
    enviados = sorted(CAMPOS_DEL_SERVIDOR & set(request.data))
    if enviados:
        raise ValidationError({c: "Lo decide el servidor: no se envía." for c in enviados})
    solicitud = SolicitudAccesoSerializer(data=request.data)
    solicitud.is_valid(raise_exception=True)
    datos = solicitud.validated_data
    # 3) El acceso debe existir (404)
    punto = get_object_or_404(PuntoAcceso.objects.select_related("terreno"), pk=datos["acceso"])
    # 4) Decidir y guardar SIEMPRE el intento, permitido o denegado
    resultado, motivo, aut = decidir_acceso_movil(persona, punto, datos.get("distancia_m"))
    intento = RegistroAcceso(punto_acceso=punto, persona=persona, autorizacion=aut, resultado=resultado,
                             motivo=motivo, medio=RegistroAcceso.Medio.MOVIL, fecha_hora=timezone.now(),
                             sentido=datos["sentido"], distancia_m=datos.get("distancia_m"))
    intento.full_clean()
    intento.save()
    return Response(IntentoAccesoSerializer(intento).data, status=status.HTTP_201_CREATED)


class AccesoMovilView(APIView):
    """POST /api/accesos/movil/  (requiere JWT)

    Body: {"acceso": 12}  · opcionales: "sentido": "entrada"|"salida", "distancia_m": 12.5 (cercanía simulada).
    Responde 201 con el intento guardado (permitido o denegado). Sin token 401, body inválido 400,
    acceso inexistente 404. El medio siempre es "movil" y la persona siempre es la dueña del token.
    """

    def post(self, request):
        return registrar_intento_movil(request)


class AccesoUidView(APIView):
    """POST /api/accesos/uid/  (solo lectores: Authorization: Lector <clave>)

    Body: {"uid": "04A1B2C3D4"}  · opcional "sentido". El acceso es el del lector (Dispositivo.punto_acceso).
    El UID identifica a la credencial y a su titular; se revisa el estado de la credencial y el permiso.
    Un JWT de una persona NO sirve aquí (401): nadie puede suplantar a otro titular enviando su UID.
    Responde 201 con el intento (permitido o denegado); sin clave de lector o clave mala 401; body inválido 400.
    """

    authentication_classes = [LectorAuthentication]
    permission_classes = [EsLector]

    def post(self, request):
        enviados = sorted(CAMPOS_DEL_SERVIDOR & set(request.data))
        if enviados:
            raise ValidationError({c: "Lo decide el servidor: no se envía." for c in enviados})
        lectura = LecturaUidSerializer(data=request.data)
        lectura.is_valid(raise_exception=True)
        datos = lectura.validated_data
        lector = request.auth
        punto = lector.punto_acceso
        if datos.get("acceso") not in (None, punto.pk):
            raise ValidationError({"acceso": f"Este lector está instalado en '{punto.nombre}' (acceso {punto.pk})."})
        resultado, motivo, aut, persona, credencial = decidir_acceso_uid(datos["uid"], punto)
        intento = RegistroAcceso(punto_acceso=punto, persona=persona, credencial=credencial, uid_recibido=datos["uid"],
                                 autorizacion=aut, resultado=resultado, motivo=motivo, medio=RegistroAcceso.Medio.UID,
                                 fecha_hora=timezone.now(), sentido=datos["sentido"])
        intento.full_clean()
        intento.save()
        return Response(IntentoAccesoSerializer(intento).data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------- invitaciones QR


class PNGRenderer(BaseRenderer):
    """Permite pedir /qr/ con Accept: image/png. Los errores (401/403/404) se siguen enviando en JSON."""

    media_type = "image/png"
    format = "png"
    charset = None
    render_style = "binary"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        if isinstance(data, bytes):
            return data
        if renderer_context and renderer_context.get("response") is not None:
            renderer_context["response"]["Content-Type"] = "application/json"
        return JSONRenderer().render(data)


class InvitacionViewSet(AlcanceMixin, mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                        GenericViewSet):
    """Invitaciones QR (requieren JWT).

    POST  /api/invitaciones/                    {"nombre_invitado": "Camila Soto", "acceso": 12} → 201
    GET   /api/invitaciones/                    las que pidió (o las de sus terrenos, si es administrador)
    GET   /api/invitaciones/{id}/               detalle con estado y código
    GET   /api/invitaciones/{id}/qr/            imagen PNG del QR (contiene codigo_qr)
    POST  /api/invitaciones/{id}/revocar/       el solicitante o el administrador del terreno
    PATCH /api/invitaciones/{id}/duracion/      {"duracion_minutos": 60} solo el administrador del terreno
    Filtros: ?estado=vigente|utilizada|revocada|vencida, ?acceso=<id>. Orden: ?ordering=emitida_en|vence_en|id.
    """

    serializer_class = InvitacionSerializer
    politica = InvitacionPolitica()
    ordering_fields = ["id", "emitida_en", "vence_en", "nombre_invitado"]
    ordering = ["-emitida_en", "-id"]
    CAMPOS_DEL_SERVIDOR = {"duracion_minutos", "vence_en", "emitida_en", "codigo_qr", "codigo", "estado",
                           "solicitante", "link_qr"}

    def get_queryset(self):
        qs = Invitacion.objects.select_related("solicitante", "punto_acceso__terreno")
        p = self.request.query_params
        if self.action == "list":
            ahora = timezone.now()
            estado = p.get("estado")
            if estado == "vencida":
                qs = qs.filter(estado=Invitacion.Estado.VIGENTE, vence_en__lte=ahora)
            elif estado == Invitacion.Estado.VIGENTE:
                qs = qs.filter(estado=estado, vence_en__gt=ahora)
            elif estado in (Invitacion.Estado.UTILIZADA, Invitacion.Estado.REVOCADA):
                qs = qs.filter(estado=estado)
            elif estado:
                raise ValidationError({"estado": "Usa vigente, utilizada, revocada o vencida."})
            if p.get("acceso"):
                if not p["acceso"].isdigit():
                    raise ValidationError({"acceso": "Debe ser un id numérico."})
                qs = qs.filter(punto_acceso_id=int(p["acceso"]))
        return self.limitar_alcance(qs)

    def create(self, request, *args, **kwargs):
        persona = persona_de(request.user)
        if persona is None:
            raise PermissionDenied("Tu cuenta no está vinculada a una persona activa: no puede invitar.")
        enviados = sorted(self.CAMPOS_DEL_SERVIDOR & set(request.data))
        if enviados:
            raise ValidationError({c: "Lo decide el servidor: no se envía." for c in enviados})
        solicitud = SolicitudInvitacionSerializer(data=request.data)
        solicitud.is_valid(raise_exception=True)
        punto = solicitud.validated_data["acceso"]
        if not self.politica.puede_crear(request.user, solicitud.validated_data):
            raise PermissionDenied("Solo el administrador del terreno o un propietario administrador que tenga "
                                   "ese acceso puede invitar por él.")
        invitacion = Invitacion(solicitante=persona, nombre_invitado=solicitud.validated_data["nombre_invitado"],
                                punto_acceso=punto, codigo=generar_codigo(), emitida_en=timezone.now(),
                                duracion_minutos=punto.terreno.duracion_invitacion_minutos)
        invitacion.calcular_vencimiento()
        invitacion.full_clean()
        invitacion.save()
        datos = InvitacionCreadaSerializer(invitacion, context={"request": request}).data
        return Response(datos, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], renderer_classes=[JSONRenderer, PNGRenderer])
    def qr(self, request, pk=None):
        invitacion = self.get_object()                   # 403 si no es el solicitante ni el administrador
        return HttpResponse(imagen_qr(invitacion.codigo), content_type="image/png")

    @action(detail=True, methods=["post"])
    def revocar(self, request, pk=None):
        invitacion = self.get_object()
        with transaction.atomic():
            revocadas = (Invitacion.objects.filter(pk=invitacion.pk, estado=Invitacion.Estado.VIGENTE,
                                                   vence_en__gt=timezone.now())
                         .update(estado=Invitacion.Estado.REVOCADA, revocada_en=timezone.now(),
                                 revocada_por=request.user))
        invitacion.refresh_from_db()
        if not revocadas:
            raise ValidationError({"estado": f"No se puede revocar: la invitación está {invitacion.estado_actual}."})
        return Response(self.get_serializer(invitacion).data)

    @action(detail=True, methods=["patch", "post"])
    def duracion(self, request, pk=None):
        invitacion = self.get_object()
        if not self.politica.es_admin_de(request.user, invitacion):
            raise PermissionDenied("Solo el administrador del terreno ajusta la duración de una invitación.")
        nueva = DuracionSerializer(data=request.data)
        nueva.is_valid(raise_exception=True)
        minutos = nueva.validated_data["duracion_minutos"]
        with transaction.atomic():
            invitacion = Invitacion.objects.select_for_update().get(pk=invitacion.pk)
            if invitacion.estado_actual != Invitacion.Estado.VIGENTE:
                raise ValidationError({"estado": f"Solo se ajusta una invitación vigente: está {invitacion.estado_actual}."})
            anterior = invitacion.duracion_minutos
            invitacion.duracion_minutos = minutos
            invitacion.calcular_vencimiento()            # desde la MISMA emisión: no se reinicia el plazo
            invitacion.full_clean()
            invitacion.save(update_fields=["duracion_minutos", "vence_en"])
            AjusteDuracion.objects.create(cambiado_por=request.user, terreno_id=invitacion.punto_acceso.terreno_id,
                                          invitacion=invitacion, anterior_minutos=anterior, nuevo_minutos=minutos)
        return Response(self.get_serializer(invitacion).data)


class AjusteDuracionViewSet(AlcanceMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet):
    """GET /api/ajustes-duracion/: auditoría de cambios de duración (quién, cuándo, anterior y nuevo).

    La ve el administrador de ese terreno y el personal. Filtros: ?terreno=<id>, ?invitacion=<id>.
    """

    serializer_class = AjusteDuracionSerializer
    politica = AjusteDuracionPolitica()
    ordering_fields = ["id", "fecha_hora"]
    ordering = ["-fecha_hora", "-id"]

    def get_queryset(self):
        qs = AjusteDuracion.objects.select_related("cambiado_por")
        p = self.request.query_params
        for param in ("terreno", "invitacion"):
            if self.action == "list" and p.get(param):
                if not p[param].isdigit():
                    raise ValidationError({param: "Debe ser un id numérico."})
                qs = qs.filter(**{f"{param}_id": int(p[param])})
        return self.limitar_alcance(qs)


class AccesoInvitacionView(APIView):
    """POST /api/accesos/invitacion/  PÚBLICO (sin JWT): canje del QR en el acceso.

    Body: {"codigo_qr": "...", "acceso": 12}. Responde 201 con el intento (permitido o denegado):
    - permitido: quién es el invitado, quién lo invitó (y desde qué vivienda o como administrador), la vigencia
      y el último ajuste de duración con quién lo hizo. La invitación queda "utilizada".
    - denegado: solo resultado y motivo, sin datos personales. Puerta incorrecta, vencida o revocada NO consumen.
    Código desconocido también queda como intento denegado (sin persona). Cuerpo inválido 400, acceso inexistente 404.
    Limitado a pocos intentos por minuto por IP (429 si se excede).
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "canje_invitacion"

    def post(self, request):
        datos = CanjeInvitacionSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        punto = get_object_or_404(PuntoAcceso.objects.select_related("terreno"), pk=datos.validated_data["acceso"])
        intento, invitacion = canjear(datos.validated_data["codigo_qr"], punto)
        respuesta = {"intento_id": intento.pk, "resultado": intento.resultado, "motivo": intento.motivo,
                     "acceso": {"id": punto.pk, "nombre": punto.nombre}}
        if intento.resultado == RegistroAcceso.Resultado.PERMITIDO:
            # Lo que ve el guardia o la pantalla de la puerta: quién es y quién lo invitó.
            fecha = serializers.DateTimeField().to_representation
            ajuste = ultimo_ajuste(invitacion)
            if ajuste:
                ajuste["fecha"] = fecha(ajuste["fecha"])
            respuesta["persona"] = {"nombre": invitacion.nombre_invitado, "tipo": "invitado"}
            respuesta["invitado_por"] = quien_invito(invitacion)
            respuesta["invitacion"] = {"id": invitacion.pk, "emitida_en": fecha(invitacion.emitida_en),
                                       "vence_en": fecha(invitacion.vence_en), "usada_en": fecha(invitacion.usada_en),
                                       "duracion_minutos": invitacion.duracion_minutos, "ultimo_ajuste": ajuste}
            respuesta["invitacion_estado"] = invitacion.estado
        return Response(respuesta, status=status.HTTP_201_CREATED)
