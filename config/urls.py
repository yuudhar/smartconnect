from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import info, inicio

# Errores en JSON también fuera de DRF (rutas inexistentes con DEBUG=False)
handler400 = "config.errores.error_400"
handler403 = "config.errores.error_403"
handler404 = "config.errores.error_404"
handler500 = "config.errores.error_500"

urlpatterns = [
    path("", inicio),                          # página de inicio con las rutas disponibles
    path("admin/", admin.site.urls),
    path("api/info/", info),                   # público: datos del proyecto y los integrantes
    path("api/token/", TokenObtainPairView.as_view()),          # login: devuelve access y refresh
    path("api/token/refresh/", TokenRefreshView.as_view()),     # renueva el access con el refresh
    path("api/", include("personas.urls")),   # CRUD Integrante 1
    path("api/", include("viviendas.urls")),  # CRUD Integrante 2
    path("api/", include("accesos.urls")),    # CRUD de puntos de acceso
]
