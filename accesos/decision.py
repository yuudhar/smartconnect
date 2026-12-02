"""La decisión de acceso: el servidor (no el cliente) decide si una persona puede pasar por un punto."""
from config.permisos import autorizaciones_vigentes

PERMITIDO, DENEGADO = "permitido", "denegado"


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
