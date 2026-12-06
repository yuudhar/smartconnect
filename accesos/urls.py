from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AccesoMovilView, AccesoUidView, AsignacionViewSet, IntentoAccesoViewSet, LlaveViewSet, PuntoAccesoViewSet

router = SimpleRouter()
router.register("puntos-acceso", PuntoAccesoViewSet, basename="punto-acceso")
router.register("asignaciones", AsignacionViewSet, basename="asignacion")
router.register("llaves", LlaveViewSet, basename="llave")
router.register("intentos-acceso", IntentoAccesoViewSet, basename="intento-acceso")   # operación + historial

urlpatterns = [
    path("accesos/movil/", AccesoMovilView.as_view(), name="acceso-movil"),   # medio móvil (JWT)
    path("accesos/uid/", AccesoUidView.as_view(), name="acceso-uid"),         # medio UID (clave de lector)
] + router.urls
