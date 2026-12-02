from rest_framework.routers import SimpleRouter

from .views import AsignacionViewSet, IntentoAccesoViewSet, LlaveViewSet, PuntoAccesoViewSet

router = SimpleRouter()
router.register("puntos-acceso", PuntoAccesoViewSet, basename="punto-acceso")
router.register("asignaciones", AsignacionViewSet, basename="asignacion")
router.register("llaves", LlaveViewSet, basename="llave")
router.register("intentos-acceso", IntentoAccesoViewSet, basename="intento-acceso")   # operación + historial

urlpatterns = router.urls
