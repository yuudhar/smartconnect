from rest_framework.routers import SimpleRouter

from .views import AsignacionViewSet, LlaveViewSet, PuntoAccesoViewSet, RegistroAccesoViewSet

router = SimpleRouter()
router.register("puntos-acceso", PuntoAccesoViewSet, basename="punto-acceso")
router.register("asignaciones", AsignacionViewSet, basename="asignacion")
router.register("llaves", LlaveViewSet, basename="llave")
router.register("registros", RegistroAccesoViewSet, basename="registro-acceso")

urlpatterns = router.urls
