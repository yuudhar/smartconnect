from django.db.models import Q
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet, ModelViewSet

from datetime import date

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from config.permisos import (AlcanceMixin, AsignacionPolitica, LlavePolitica, PuntoAccesoPolitica,
                             RegistroAccesoPolitica, es_staff, persona_de, puede_otorgar_en)
from config.protegido import BorradoProtegidoMixin

from .autenticacion import EsLector, LectorAuthentication
from .decision import decidir_acceso_movil, decidir_acceso_uid
from .models import Autorizacion, PuntoAcceso, RegistroAcceso
from .serializers import (AsignacionSerializer, IntentoAccesoSerializer, LecturaUidSerializer, LlaveSerializer,
                          PuntoAccesoSerializer, SolicitudAccesoSerializer)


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
        if desde:
            qs = qs.filter(fecha_hora__date__gte=desde)
        if hasta:
            qs = qs.filter(fecha_hora__date__lte=hasta)
        return qs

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
