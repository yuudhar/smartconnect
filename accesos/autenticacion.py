"""Autenticación del lector UID: el dispositivo se identifica con su propia clave, no con un JWT.

    Authorization: Lector <clave>

Un JWT de una persona (Bearer) no sirve en el endpoint del lector: así nadie puede hacerse pasar por el
lector y enviar el UID de otro titular.
"""
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from .models import Dispositivo

PALABRA = "Lector"


class CuentaDeLector:
    """Usuario mínimo que representa al dispositivo dentro de la petición (request.user)."""

    is_authenticated = True
    is_active = True
    is_staff = False
    is_superuser = False
    pk = None

    def __init__(self, dispositivo):
        self.dispositivo = dispositivo

    def __str__(self):
        return f"lector {self.dispositivo.pk}"


class LectorAuthentication(BaseAuthentication):
    def authenticate(self, request):
        partes = get_authorization_header(request).split()
        if not partes or partes[0].lower() != PALABRA.lower().encode():
            return None                         # no es un lector: queda sin autenticar → 401
        if len(partes) != 2:
            raise AuthenticationFailed(f"Encabezado inválido. Usa: Authorization: {PALABRA} <clave>")
        clave = partes[1].decode(errors="ignore")
        dispositivo = (Dispositivo.objects.select_related("punto_acceso__terreno")
                       .filter(clave_hash=Dispositivo.hash_de(clave), activo=True).first())
        if dispositivo is None:
            raise AuthenticationFailed("Clave de lector inválida o lector desactivado.")
        return CuentaDeLector(dispositivo), dispositivo

    def authenticate_header(self, request):
        return f'{PALABRA} realm="api"'          # hace que la falta de credencial responda 401 (no 403)


class EsLector(BasePermission):
    message = "Este endpoint es solo para lectores UID (Authorization: Lector <clave>)."

    def has_permission(self, request, view):
        return isinstance(request.auth, Dispositivo)
