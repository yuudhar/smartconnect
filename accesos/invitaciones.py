"""Invitaciones QR: quién puede invitar, el código, la imagen QR y el canje de un solo uso.

Recorrido:
1. POST /api/invitaciones/ (JWT): el propietario administrador pide una invitación para un amigo y un acceso.
   El servidor genera el código, toma la duración del terreno y calcula el vencimiento.
2. El solicitante comparte el QR (GET /api/invitaciones/{id}/qr/), que contiene el mismo codigo_qr.
3. POST /api/accesos/invitacion/ (público, sin JWT): el lector de QR envía codigo_qr y acceso.
   Se revisa código, puerta, revocación, uso y vencimiento; si todo está bien se consume en la misma
   transacción en que se guarda el intento.
"""
import io
import secrets

from django.db import transaction
from django.utils import timezone

from config.permisos import autorizaciones_vigentes

from .decision import DENEGADO, PERMITIDO
from .models import AjusteDuracion, AutorizacionPunto, Invitacion, RegistroAcceso


def generar_codigo():
    """64 caracteres hexadecimales aleatorios (en minúsculas: así compara igual en SQLite y en MariaDB)."""
    return secrets.token_hex(32)


def puede_invitar(persona, punto):
    """El administrador del terreno, o un propietario administrador vigente que tenga ese acceso.

    Propietarios normales, arrendatarios, residentes, trabajadores e invitados no generan invitaciones.
    """
    if persona is None:
        return False
    if punto.terreno.administrador_id == persona.pk:
        return True
    propias = autorizaciones_vigentes(persona).filter(rol__puede_otorgar=True, terreno_id=punto.terreno_id)
    return AutorizacionPunto.objects.filter(autorizacion__in=propias, punto_acceso=punto).exists()


def quien_invito(invitacion):
    """Quién dio la invitación y desde dónde: {"nombre": "Ana Rojas Pinto", "como": "propietario administrador de LR-A-101"}."""
    solicitante, punto = invitacion.solicitante, invitacion.punto_acceso
    if punto.terreno.administrador_id == solicitante.pk:
        return {"nombre": str(solicitante), "como": f"administrador del terreno {punto.terreno.nombre}"}
    propias = autorizaciones_vigentes(solicitante).filter(rol__puede_otorgar=True, terreno_id=punto.terreno_id)
    via = (AutorizacionPunto.objects.filter(autorizacion__in=propias, punto_acceso=punto)
           .select_related("autorizacion__vivienda").order_by("autorizacion__vivienda__codigo").first())
    vivienda = via.autorizacion.vivienda if via else None
    return {"nombre": str(solicitante),
            "como": f"propietario administrador de {vivienda.codigo}" if vivienda else "propietario administrador"}


def ultimo_ajuste(invitacion):
    """El último cambio de duración de esta invitación (quién, cuándo, de cuánto a cuánto) o None."""
    from config.permisos import persona_de
    ajuste = AjusteDuracion.objects.filter(invitacion=invitacion).select_related("cambiado_por").first()
    if ajuste is None:
        return None
    persona = persona_de(ajuste.cambiado_por)
    return {"por": str(persona) if persona else ajuste.cambiado_por.get_username(), "fecha": ajuste.fecha_hora,
            "anterior_minutos": ajuste.anterior_minutos, "nuevo_minutos": ajuste.nuevo_minutos}


def imagen_qr(codigo):
    """PNG con el código dentro (librerías en Python puro: qrcode + pypng)."""
    import qrcode
    from qrcode.image.pure import PyPNGImage
    salida = io.BytesIO()
    qrcode.make(codigo, image_factory=PyPNGImage, box_size=8, border=2).save(salida)
    return salida.getvalue()


def motivo_de_rechazo(invitacion, punto, ahora):
    """None si se puede canjear; si no, el motivo. Nada de esto consume la invitación."""
    if invitacion is None:
        return "Código desconocido"
    if invitacion.punto_acceso_id != punto.pk:
        return "La invitación no es para este acceso"
    if invitacion.estado == Invitacion.Estado.REVOCADA:
        return "Invitación revocada"
    if invitacion.estado == Invitacion.Estado.UTILIZADA:
        return "Invitación ya utilizada"
    if invitacion.vence_en <= ahora:
        return "Invitación vencida"
    if not punto.activo:
        return "Punto de acceso deshabilitado"
    solicitante = invitacion.solicitante
    if not solicitante.activo or not puede_invitar(solicitante, punto):
        return "El solicitante ya no autoriza este acceso"
    return None


def canjear(codigo, punto):
    """Revisa la invitación y guarda el intento (medio qr). Devuelve (intento, invitacion o None).

    Un solo uso aunque lleguen dos canjes al mismo tiempo: el consumo es un UPDATE condicional
    (WHERE estado='vigente' AND vence_en > ahora). La base garantiza que solo UNA petición lo logra; la otra
    actualiza 0 filas y queda denegada. El UPDATE y el intento se guardan en la misma transacción.
    """
    with transaction.atomic():
        ahora = timezone.now()
        invitacion = (Invitacion.objects.select_related("solicitante", "punto_acceso__terreno")
                      .filter(codigo=codigo).first())
        motivo = motivo_de_rechazo(invitacion, punto, ahora)
        resultado = DENEGADO
        if motivo is None:
            consumidas = (Invitacion.objects
                          .filter(pk=invitacion.pk, estado=Invitacion.Estado.VIGENTE, vence_en__gt=ahora)
                          .update(estado=Invitacion.Estado.UTILIZADA, usada_en=ahora))
            if consumidas == 1:
                resultado, motivo = PERMITIDO, "Invitación vigente"
                invitacion.estado, invitacion.usada_en = Invitacion.Estado.UTILIZADA, ahora
            else:
                motivo = "Invitación ya utilizada"          # otra petición la usó un instante antes
        intento = RegistroAcceso(punto_acceso=punto, medio=RegistroAcceso.Medio.QR, invitacion=invitacion,
                                 persona=None, resultado=resultado, motivo=motivo, fecha_hora=ahora)
        intento.full_clean()
        intento.save()
    return intento, invitacion
