from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import PersonaViewSet, RegistroView

router = SimpleRouter()
router.register("personas", PersonaViewSet, basename="persona")

urlpatterns = [
    path("registro/", RegistroView.as_view(), name="registro"),   # sin token: la cuenta queda pendiente
] + router.urls
