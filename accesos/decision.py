"""La decisión de acceso: el servidor (no el cliente) decide si una persona puede pasar por un punto."""
from config.permisos import autorizaciones_vigentes

PERMITIDO, DENEGADO = "permitido", "denegado"

# Cercanía simulada del acceso móvil: más lejos que esto (en metros) se deniega.
RANGO_CERCANIA_M = 50


def decidir_acceso(persona, punto):
    """Devuelve (resultado, motivo, autorizacion) para un intento de `persona` en `punto`.

    1. El punto debe estar habilitado.
    2. La persona necesita una autorización VIGENTE (activa y con fecha de hoy) que incluya ese punto.
    3. Si no la tiene, el motivo explica por qué: el punto no es suyo, su autorización venció o fue
       revocada, o no tiene ningún vínculo con ese terreno.
    """
    if not punto.activo:
        return DENEGADO, "Punto de acceso deshabilitado", None
    vigentes = autorizaciones_vigentes(persona)
    aut = vigentes.filter(puntos=punto).select_related("rol").order_by("id").first()
    if aut:
        return PERMITIDO, f"Autorización vigente: {aut.rol.nombre}", aut
    if vigentes.filter(terreno_id=punto.terreno_id).exists():
        return DENEGADO, "Punto de acceso no autorizado", None
    if persona.autorizaciones.filter(puntos=punto).exists():
        return DENEGADO, "Autorización vencida o revocada", None
    return DENEGADO, "Sin autorización en este terreno", None


def decidir_acceso_movil(persona, punto, distancia_m=None):
    """Igual que decidir_acceso, pero antes revisa la cercanía simulada que informa la app.

    Si la app no manda distancia_m se asume que la persona está frente al acceso.
    """
    if distancia_m is not None and distancia_m > RANGO_CERCANIA_M:
        return DENEGADO, "Fuera del rango de cercanía", None
    return decidir_acceso(persona, punto)


def decidir_acceso_uid(uid, punto):
    """Lector UID: el UID identifica a la credencial y a su titular.

    Devuelve (resultado, motivo, autorizacion, persona, credencial). Orden de revisión:
    1. UID desconocido → denegado, sin persona (se guarda el UID recibido).
    2. Credencial bloqueada o perdida → denegado.
    3. Titular desactivado → denegado.
    4. La regla de siempre (decidir_acceso): punto habilitado y autorización vigente para ese punto.
    """
    from personas.models import Credencial
    credencial = Credencial.objects.select_related("persona").filter(uid=uid).first()
    if credencial is None:
        return DENEGADO, "Credencial desconocida", None, None, None
    persona = credencial.persona
    if credencial.estado != Credencial.Estado.ACTIVA:
        return DENEGADO, f"Credencial {credencial.estado}", None, persona, credencial
    if not persona.activo:
        return DENEGADO, "Titular desactivado", None, persona, credencial
    resultado, motivo, aut = decidir_acceso(persona, punto)
    return resultado, motivo, aut, persona, credencial
