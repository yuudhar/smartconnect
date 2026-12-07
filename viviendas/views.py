from django.db import transaction
from django.db.models import Q
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from accesos.models import AjusteDuracion
from accesos.serializers import DuracionSerializer

from config.permisos import (AlcanceMixin, EdificioPolitica, TerrenoPolitica, ViviendaPolitica)
from config.protegido import BorradoProtegidoMixin

from .models import Edificio, Terreno, Vivienda
from .serializers import EdificioSerializer, TerrenoSerializer, ViviendaSerializer


class ViviendaViewSet(AlcanceMixin, BorradoProtegidoMixin, ModelViewSet):
    """CRUD de viviendas (requiere token JWT). Filtros: ?terreno=<id>, ?edificio=<id>, ?tipo=casa|departamento, ?activa=true|false."""

    serializer_class = ViviendaSerializer

    # Orden: ?ordering=<campo> o ?ordering=-<campo>. Sin parámetro: por id. El id desempata.
    ordering_fields = ["id", "codigo", "numero", "tipo", "terreno"]
    ordering = ["id"]
    politica = ViviendaPolitica()

    def get_queryset(self):
        qs = Vivienda.objects.select_related("terreno", "edificio").prefetch_related(
            "autorizaciones__persona", "autorizaciones__rol").order_by("id")
        p = self.request.query_params
        for campo in ("terreno", "edificio"):
            if p.get(campo, "").isdigit():
                qs = qs.filter(**{f"{campo}_id": int(p[campo])})
        if p.get("tipo") in Vivienda.Tipo.values:
            qs = qs.filter(tipo=p["tipo"])
        if p.get("activa") in ("true", "false"):
            qs = qs.filter(activa=(p["activa"] == "true"))
        return self.limitar_alcance(qs)


class TerrenoViewSet(AlcanceMixin, BorradoProtegidoMixin, ModelViewSet):
    """CRUD de terrenos (requiere token JWT). Filtros: ?buscar=texto (código, nombre o dirección), ?administrador=<id>, ?activo=true|false."""

    serializer_class = TerrenoSerializer

    # Orden: ?ordering=<campo> o ?ordering=-<campo>. Sin parámetro: por id. El id desempata.
    ordering_fields = ["id", "codigo", "nombre", "creado_en"]
    ordering = ["id"]
    politica = TerrenoPolitica()

    def get_queryset(self):
        qs = Terreno.objects.select_related("administrador").prefetch_related("edificios").order_by("id")
        p = self.request.query_params
        if p.get("buscar"):
            qs = qs.filter(Q(codigo__icontains=p["buscar"]) | Q(nombre__icontains=p["buscar"])
                           | Q(direccion__icontains=p["buscar"]))
        if p.get("administrador", "").isdigit():
            qs = qs.filter(administrador_id=int(p["administrador"]))
        if p.get("activo") in ("true", "false"):
            qs = qs.filter(activo=(p["activo"] == "true"))
        return self.limitar_alcance(qs)

    @action(detail=True, methods=["post", "patch"], url_path="duracion-invitaciones")
    def duracion_invitaciones(self, request, pk=None):
        """POST /api/terrenos/{id}/duracion-invitaciones/ {"duracion_minutos": 45}

        Solo el administrador del terreno (o el personal). Afecta a las invitaciones NUEVAS; las existentes se
        ajustan una por una. Queda registrado quién lo cambió, cuándo y los valores anterior y nuevo.
        """
        terreno = self.get_object()                       # 403 si no lo administra
        nueva = DuracionSerializer(data=request.data)
        nueva.is_valid(raise_exception=True)
        with transaction.atomic():
            anterior = terreno.duracion_invitacion_minutos
            terreno.duracion_invitacion_minutos = nueva.validated_data["duracion_minutos"]
            terreno.save(update_fields=["duracion_invitacion_minutos"])
            AjusteDuracion.objects.create(cambiado_por=request.user, terreno=terreno, anterior_minutos=anterior,
                                          nuevo_minutos=terreno.duracion_invitacion_minutos)
        return Response(self.get_serializer(terreno).data)


class EdificioViewSet(AlcanceMixin, ReadOnlyModelViewSet):
    """Solo lectura (requiere token JWT): para consultar los id de edificio al crear departamentos."""

    serializer_class = EdificioSerializer

    # Orden: ?ordering=<campo> o ?ordering=-<campo>. Sin parámetro: por id. El id desempata.
    ordering_fields = ["id", "nombre", "pisos", "terreno"]
    ordering = ["id"]
    politica = EdificioPolitica()

    def get_queryset(self):
        return self.limitar_alcance(Edificio.objects.order_by("id"))
