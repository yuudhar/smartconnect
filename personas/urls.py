from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import CredencialViewSet, PersonaViewSet, RegistroView

router = SimpleRouter()
router.register("personas", PersonaViewSet, basename="persona")
router.register("credenciales", CredencialViewSet, basename="credencial")

urlpatterns = [
    path("registro/", RegistroView.as_view(), name="registro"),   # sin token: la cuenta queda pendiente
] + router.urls
