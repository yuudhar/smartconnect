"""Errores en JSON para lo que no pasa por DRF: rutas inexistentes y errores internos.

Dentro de la API, DRF ya responde los errores en JSON ({"detail": ...} o {"campo": [...]}).
Estos manejadores cubren el resto (ej. /api/no-existe/) cuando DEBUG=False; se registran en config/urls.py.
"""
from django.http import JsonResponse


def error_400(request, exception=None):
    return JsonResponse({"detail": "Solicitud inválida."}, status=400)


def error_403(request, exception=None):
    return JsonResponse({"detail": "No tienes permiso para acceder a este recurso."}, status=403)


def error_404(request, exception=None):
    return JsonResponse({"detail": f"La ruta {request.path} no existe."}, status=404)


def error_500(request):
    return JsonResponse({"detail": "Error interno del servidor."}, status=500)
