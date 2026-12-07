from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (AccesoInvitacionView, AccesoMovilView, AccesoUidView, AjusteDuracionViewSet, AsignacionViewSet,
                    IntentoAccesoViewSet, InvitacionViewSet, LlaveViewSet, PuntoAccesoViewSet)

router = SimpleRouter()
router.register("puntos-acceso", PuntoAccesoViewSet, basename="punto-acceso")
router.register("asignaciones", AsignacionViewSet, basename="asignacion")
router.register("llaves", LlaveViewSet, basename="llave")
router.register("intentos-acceso", IntentoAccesoViewSet, basename="intento-acceso")   # operación + historial
router.register("invitaciones", InvitacionViewSet, basename="invitacion")
router.register("ajustes-duracion", AjusteDuracionViewSet, basename="ajuste-duracion")

urlpatterns = [
    path("accesos/movil/", AccesoMovilView.as_view(), name="acceso-movil"),   # medio móvil (JWT)
    path("accesos/uid/", AccesoUidView.as_view(), name="acceso-uid"),         # medio UID (clave de lector)
    path("accesos/invitacion/", AccesoInvitacionView.as_view(), name="acceso-invitacion"),   # QR (público)
] + router.urls
