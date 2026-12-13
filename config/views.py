from django.http import JsonResponse
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from django.urls import URLResolver, get_resolver


def inicio(request):
    """Página de inicio: muestra las rutas de la API que están disponibles."""
    rutas = []
    for p in get_resolver().url_patterns:
        if isinstance(p, URLResolver) and str(p.pattern) == "api/":
            for sub in p.url_patterns:
                ruta = str(sub.pattern).lstrip("^").rstrip("$")
                if "format" not in ruta:
                    rutas.append("/api/" + ruta.replace("(?P<pk>[^/.]+)", "{id}"))
    return JsonResponse(
        {
            "api": "SmartConnect",
            "estado": "funcionando",
            "rutas": sorted(set(rutas)) or ["(todavía no hay CRUD: se agregan en las ramas feature/personas y feature/viviendas)"],
            "admin": "/admin/",
        },
        json_dumps_params={"ensure_ascii": False, "indent": 2},
    )


@api_view(["GET"])
@authentication_classes([])          # público: ni siquiera revisa el token (un token vencido no da 401 aquí)
@permission_classes([AllowAny])
def info(request):
    """GET /api/info/: datos del proyecto. Público, 200, un objeto (sin paginación)."""
    return Response({
        "autor": ["Matías Cavieres Mora", "Matías Quiroz Nuñez"],
        "asignatura": "Programación Back End",
        "proyecto": "SmartConnect",
        "descripcion": ("API REST para administrar terrenos residenciales, viviendas, personas y puntos de acceso, "
                        "con login JWT, permisos por terreno y vivienda, ingreso por UID, móvil o invitación QR "
                        "e historial de intentos de acceso. La apertura física es simulada."),
        "version": "1.0",
    })
