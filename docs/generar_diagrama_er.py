"""Genera el diagrama entidad-relación (docs/diagrama_er_v7.svg y .png) con notación pata de gallo.

    python docs/generar_diagrama_er.py

Antes de dibujar compara cada entidad con los modelos de Django: si a una tabla le falta o le sobra una
columna, se detiene (así el diagrama no queda desactualizado). El PNG se genera solo si está instalado
cairosvg (pip install cairosvg); si no, queda el SVG, que se abre en cualquier navegador.
"""
import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parent.parent
ANCHO_CAJA, FILA, CABECERA = 360, 26, 42
AZUL, LINEA, TEXTO, GRIS, FONDO_FILA = "#1e40af", "#334155", "#111827", "#6b7280", "#f1f5f9"
COLOR_CLAVE = {"PK": "#b45309", "FK": "#047857", "UK": "#7c3aed"}

# ---------------------------------------------------------------- entidades: (x, y, tabla, subtítulo, campos)
# campo: (clave, nombre, tipo). Los campos con nombre entre paréntesis son restricciones, no columnas.
ENTIDADES = {
    "Cuenta": (60, 140, "auth_user", "login (Django) · JWT", [
        ("PK", "id", "integer"), ("UK", "username", "varchar(150)"), ("", "password", "hash PBKDF2"),
        ("", "is_staff", "boolean · personal"), ("", "is_active", "boolean")]),
    "Persona": (60, 400, "personas_persona", "personas", [
        ("PK", "id", "bigint"), ("UK", "rut", "varchar(12)"), ("", "nombres", "varchar(80) · mín. 3"),
        ("", "apellidos", "varchar(80) · mín. 3"), ("UK", "email", "varchar(254)"), ("", "telefono", "varchar(20) · null"),
        ("", "activo", "boolean"), ("", "documento_verificado", "boolean"), ("", "creado_en", "datetime"),
        ("FK", "usuario_id", "→ Cuenta · null · único")]),
    "Credencial": (60, 1000, "personas_credencial", "RFID · tarjeta o llavero", [
        ("PK", "id", "bigint"), ("UK", "uid", "varchar(32) · hexadecimal"), ("FK", "persona_id", "→ Persona (titular)"),
        ("", "tipo", "tarjeta | llavero"), ("", "estado", "activa | bloqueada | perdida"), ("", "fecha_emision", "date")]),
    "Vivienda": (520, 140, "viviendas_vivienda", "casa o departamento", [
        ("PK", "id", "bigint"), ("UK", "codigo", "varchar(20)"), ("", "tipo", "casa | departamento"),
        ("", "numero", "varchar(20)"), ("FK", "terreno_id", "→ Terreno"),
        ("FK", "edificio_id", "→ Edificio · null si es casa"), ("", "activa", "boolean")]),
    "Autorizacion": (520, 460, "accesos_autorizacion", "vínculo de la persona", [
        ("PK", "id", "bigint"), ("FK", "persona_id", "→ Persona (recibe)"), ("FK", "terreno_id", "→ Terreno"),
        ("FK", "vivienda_id", "→ Vivienda · null = terreno"), ("FK", "rol_id", "→ Rol"),
        ("FK", "otorgada_por_id", "→ Persona · null"), ("", "fecha_inicio", "date"),
        ("", "fecha_fin", "date · null = indefinida"), ("", "activa", "boolean")]),
    "RegistroAcceso": (520, 1000, "accesos_registroacceso", "intento de acceso · historial", [
        ("PK", "id", "bigint"), ("", "fecha_hora", "datetime (servidor)"), ("FK", "punto_acceso_id", "→ PuntoAcceso"),
        ("", "sentido", "entrada | salida"), ("", "medio", "uid | movil | qr"), ("FK", "persona_id", "→ Persona · null"),
        ("FK", "credencial_id", "→ Credencial · null (uid)"), ("", "uid_recibido", "varchar(32) · null (uid)"),
        ("FK", "autorizacion_id", "→ Autorizacion · null"), ("FK", "invitacion_id", "→ Invitacion · null (qr)"),
        ("", "resultado", "permitido | denegado"), ("", "motivo", "varchar(120) · null"),
        ("", "distancia_m", "decimal · null (movil)")]),
    "AperturaDispositivo": (520, 1460, "accesos_aperturadispositivo", "prevista · integración", [
        ("PK", "id", "bigint"), ("FK", "registro_id", "→ RegistroAcceso · único"), ("", "fecha_hora", "datetime"),
        ("", "estado", "abrio | no_abrio | sin_respuesta")]),
    "Edificio": (980, 140, "viviendas_edificio", "solo para departamentos", [
        ("PK", "id", "bigint"), ("FK", "terreno_id", "→ Terreno"), ("", "nombre", "varchar(50) · mín. 3"),
        ("", "pisos", "integer"), ("", "activo", "boolean"), ("UK", "(terreno_id, nombre)", "único")]),
    "Rol": (980, 470, "accesos_rol", "tipo de participación", [
        ("PK", "id", "bigint"), ("UK", "nombre", "propietario_admin | … | operador"),
        ("", "descripcion", "varchar(120)"), ("", "ambito", "vivienda | terreno"), ("", "puede_otorgar", "boolean")]),
    "AutorizacionPunto": (980, 700, "accesos_autorizacionpunto", "puntos permitidos · N:M", [
        ("PK", "id", "bigint"), ("FK", "autorizacion_id", "→ Autorizacion"), ("FK", "punto_acceso_id", "→ PuntoAcceso"),
        ("UK", "(autorizacion_id, punto_acceso_id)", "único")]),
    "Invitacion": (980, 1000, "accesos_invitacion", "QR · un solo uso", [
        ("PK", "id", "bigint"), ("FK", "solicitante_id", "→ Persona"), ("", "nombre_invitado", "varchar(80) · sin cuenta"),
        ("FK", "punto_acceso_id", "→ PuntoAcceso"), ("UK", "codigo", "char(64) hex aleatorio"),
        ("", "emitida_en", "datetime"), ("", "duracion_minutos", "1 … 1440"), ("", "vence_en", "emitida + duración"),
        ("", "estado", "vigente | utilizada | revocada"), ("", "usada_en", "datetime · null"),
        ("", "revocada_en", "datetime · null"), ("FK", "revocada_por_id", "→ Cuenta · null")]),
    "Terreno": (1440, 140, "viviendas_terreno", "cercado · con administrador", [
        ("PK", "id", "bigint"), ("UK", "codigo", "varchar(20)"), ("", "nombre", "varchar(80) · mín. 3"),
        ("", "direccion", "varchar(150)"), ("FK", "administrador_id", "→ Persona"), ("", "latitud", "decimal · null"),
        ("", "longitud", "decimal · null"), ("", "activo", "boolean"), ("", "creado_en", "datetime"),
        ("", "duracion_invitacion_minutos", "30 · 1 … 1440")]),
    "PuntoAcceso": (1440, 560, "accesos_puntoacceso", "entradas y puertas", [
        ("PK", "id", "bigint"), ("", "nombre", "varchar(80) · mín. 3"), ("", "tipo", "peatonal | vehicular | puerta"),
        ("FK", "terreno_id", "→ Terreno"), ("FK", "edificio_id", "→ Edificio · null"),
        ("FK", "vivienda_id", "→ Vivienda · null"), ("", "latitud", "decimal · null"),
        ("", "longitud", "decimal · null"), ("", "activo", "boolean")]),
    "Dispositivo": (1440, 1000, "accesos_dispositivo", "lector UID · clave propia", [
        ("PK", "id", "bigint"), ("", "nombre", "varchar(80) · mín. 3"), ("FK", "punto_acceso_id", "→ PuntoAcceso"),
        ("UK", "clave_hash", "char(64) SHA-256"), ("", "activo", "boolean"), ("", "creado_en", "datetime")]),
    "AjusteDuracion": (1440, 1260, "accesos_ajusteduracion", "auditoría de duración", [
        ("PK", "id", "bigint"), ("", "fecha_hora", "datetime"), ("FK", "cambiado_por_id", "→ Cuenta"),
        ("FK", "terreno_id", "→ Terreno"), ("FK", "invitacion_id", "→ Invitacion · null = predeterminada"),
        ("", "anterior_minutos", "integer"), ("", "nuevo_minutos", "integer")]),
}
PUNTEADAS = {"AperturaDispositivo"}          # entidad prevista para la integración física

# ---------------------------------------------------------------- relaciones
# (puntos de la línea, marca en el primer extremo, marca en el último, texto, cardinalidad, posición del texto)
# Marcas: "1" uno obligatorio · "01" cero o uno · "N" uno o muchos · "0N" cero o muchos
RELACIONES = [
    ([(200, 312), (200, 400)], "01", "01", "cuenta de login", "0..1 : 0..1", (215, 350, "start")),
    ([(420, 430), (460, 430), (460, 100), (1620, 100), (1620, 140)], "1", "0N", "administra el terreno", "1 : 0..N",
     (1040, 95, "middle")),
    ([(1720, 140), (1720, 80), (700, 80), (700, 140)], "1", "0N", "casas y deptos del terreno", "1 : 0..N",
     (1200, 75, "middle")),
    ([(1440, 200), (1340, 200)], "1", "0N", "tiene", "1 : 0..N", (1390, 200, "middle", "2")),
    ([(880, 300), (980, 300)], "0N", "01", "departamentos", "0..1 : 0..N", (930, 300, "middle", "2")),
    ([(1700, 442), (1700, 560)], "1", "0N", "entradas", "1 : 0..N", (1715, 500, "start")),
    ([(1340, 310), (1400, 310), (1400, 640), (1440, 640)], "01", "0N", "accesos del edificio", "0..1 : 0..N",
     (1240, 360, "middle")),
    ([(840, 364), (840, 390), (1380, 390), (1380, 666), (1440, 666)], "01", "0N", "puerta propia", "0..1 : 0..N",
     (1100, 385, "middle")),
    ([(640, 364), (640, 460)], "01", "0N", "personas de la vivienda", "0..1 : 0..N", (655, 420, "start")),
    ([(1440, 420), (800, 420), (800, 460)], "1", "0N", "vínculo con el terreno", "1 : 0..N", (1100, 437, "middle")),
    ([(880, 600), (980, 600)], "0N", "1", "tiene rol", "0..N : 1", (930, 600, "middle", "2")),
    ([(880, 720), (980, 720)], "1", "N", "permite usar", "1 : 1..N", (930, 720, "middle", "2")),
    ([(1340, 790), (1440, 790)], "0N", "1", "es usado en", "1 : 0..N", (1390, 790, "middle", "2")),
    ([(420, 540), (520, 540)], "1", "0N", "recibe", "1 : 0..N", (470, 540, "middle", "2")),
    ([(420, 680), (520, 680)], "01", "0N", "otorga", "0..1 : 0..N", (470, 680, "middle", "2")),
    ([(150, 702), (150, 1000)], "1", "0N", "es titular de", "1 : 0..N", (165, 850, "start")),
    ([(380, 702), (380, 960), (480, 960), (480, 1080), (520, 1080)], "01", "0N", "intenta entrar (uid, movil)",
     "0..1 : 0..N", (395, 900, "start")),
    ([(420, 1160), (520, 1160)], "01", "0N", "se lee en", "0..1 : 0..N", (470, 1160, "middle", "2")),
    ([(700, 736), (700, 1000)], "01", "0N", "justifica", "0..1 : 0..N", (715, 870, "start")),
    ([(1500, 836), (1500, 940), (820, 940), (820, 1000)], "1", "0N", "registra", "1 : 0..N", (1150, 935, "middle")),
    ([(1720, 836), (1720, 1000)], "1", "0N", "lector instalado", "1 : 0..N", (1735, 925, "start", "2")),
    ([(1600, 836), (1600, 970), (1260, 970), (1260, 1000)], "1", "0N", "invitación para", "1 : 0..N",
     (1430, 990, "middle")),
    ([(60, 500), (30, 500), (30, 1660), (1100, 1660), (1100, 1354)], "1", "0N", "solicita invitaciones", "1 : 0..N",
     (700, 1655, "middle")),
    ([(880, 1300), (980, 1300)], "0N", "01", "canje (qr)", "0..1 : 0..N", (930, 1300, "middle", "2")),
    ([(700, 1380), (700, 1460)], "1", "01", "confirma apertura", "1 : 0..1", (715, 1420, "start")),
    ([(1800, 300), (1850, 300), (1850, 1360), (1800, 1360)], "1", "0N", "duración predeterminada", "1 : 0..N",
     (1866, 1100, "middle", "rot")),
    ([(1340, 1320), (1440, 1320)], "01", "0N", "ajustes", "0..1 : 0..N", (1390, 1320, "middle", "2")),
    ([(300, 140), (300, 50), (1880, 50), (1880, 1440), (1800, 1440)], "1", "0N", "cambió la duración",
     "1 : 0..N", (1090, 45, "middle")),
]

NOTA = [
    ("b", "Medios de acceso (RegistroAcceso.medio)"),
    ("", "uid: el lector (Dispositivo) se autentica con su clave;"),
    ("", "    el UID identifica la Credencial y su titular."),
    ("", "movil: la persona sale del JWT (Cuenta → Persona)."),
    ("", "qr: Invitacion sin cuenta; persona_id = null."),
    ("b", "Roles (Rol.ambito)"),
    ("", "vivienda: propietario_admin · propietario ·"),
    ("", "    arrendatario · residente · invitado"),
    ("", "terreno: trabajador · operador (solo consulta)"),
    ("b", "Invitación"),
    ("", "vence_en = emitida_en + duracion_minutos."),
    ("", "Un solo uso: UPDATE condicional al canjear."),
    ("", "El código no se guarda en el historial."),
]


def verificar_con_los_modelos():
    """Cada columna de cada tabla debe estar en el diagrama, y viceversa."""
    sys.path.insert(0, str(RAIZ))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("SECRET_KEY", "solo-para-generar-el-diagrama")
    import django
    django.setup()
    from django.apps import apps
    errores = []
    for nombre, (_, _, tabla, _, campos) in ENTIDADES.items():
        dibujadas = {n for _, n, _ in campos if not n.startswith("(")}
        if tabla == "auth_user":
            continue                                  # de auth_user solo se muestran las columnas que se usan
        modelo = next((m for m in apps.get_models() if m._meta.db_table == tabla), None)
        if modelo is None:
            errores.append(f"{nombre}: no existe la tabla {tabla}")
            continue
        reales = {f.column for f in modelo._meta.concrete_fields}
        if reales != dibujadas:
            errores.append(f"{nombre}: faltan {sorted(reales - dibujadas)} · sobran {sorted(dibujadas - reales)}")
    propias = {m._meta.db_table for m in apps.get_models() if m._meta.app_label in ("personas", "viviendas", "accesos")}
    faltan = propias - {e[2] for e in ENTIDADES.values()}
    if faltan:
        errores.append(f"Tablas sin dibujar: {sorted(faltan)}")
    if errores:
        raise SystemExit("El diagrama no coincide con los modelos:\n  " + "\n  ".join(errores))


def caja(x, y, nombre, subtitulo, campos, punteada):
    alto = CABECERA + FILA * len(campos)
    trazo = ' stroke-dasharray="7 5"' if punteada else ""
    s = [f'<rect x="{x}" y="{y}" width="{ANCHO_CAJA}" height="{alto}" rx="6" fill="#ffffff" stroke="{LINEA}" '
         f'stroke-width="1.6"{trazo}/>',
         f'<path d="M{x} {y + 6} a6 6 0 0 1 6 -6 h{ANCHO_CAJA - 12} a6 6 0 0 1 6 6 v{CABECERA - 6} h-{ANCHO_CAJA} z" '
         f'fill="{AZUL}"/>',
         f'<text x="{x + 14}" y="{y + 27}" font-size="16" font-weight="bold" fill="#ffffff">{escape(nombre)}</text>',
         f'<text x="{x + ANCHO_CAJA - 12}" y="{y + 27}" font-size="11" fill="#bfdbfe" text-anchor="end">'
         f'{escape(subtitulo)}</text>']
    for i, (clave, campo, tipo) in enumerate(campos):
        fy = y + CABECERA + FILA * i
        if i % 2:
            s.append(f'<rect x="{x + 1}" y="{fy}" width="{ANCHO_CAJA - 2}" height="{FILA}" fill="{FONDO_FILA}"/>')
        if clave:
            s.append(f'<text x="{x + 12}" y="{fy + 18}" font-size="11" font-weight="bold" fill="{COLOR_CLAVE[clave]}">'
                     f'{clave}</text>')
        peso = ' font-weight="bold"' if clave == "PK" else ""
        tam = 12 if len(campo) > 24 else 13
        s.append(f'<text x="{x + 42}" y="{fy + 18}" font-size="{tam}" fill="{TEXTO}"{peso}>{escape(campo)}</text>')
        s.append(f'<text x="{x + ANCHO_CAJA - 12}" y="{fy + 18}" font-size="11" fill="{GRIS}" text-anchor="end">'
                 f'{escape(tipo)}</text>')
    return s


def marca(extremo, anterior, tipo):
    """Símbolo pata de gallo en `extremo`; la línea llega desde `anterior`."""
    (ex, ey), (px, py) = extremo, anterior
    largo = max(abs(ex - px), abs(ey - py)) or 1
    dx, dy = (ex - px) / largo, (ey - py) / largo          # dirección hacia la caja
    nx, ny = -dy, dx                                        # perpendicular
    punto = lambda d, n=0: (ex - dx * d + nx * n, ey - dy * d + ny * n)
    s = []

    def barra(d):
        a, b = punto(d, 8), punto(d, -8)
        s.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{LINEA}" stroke-width="1.8"/>')

    def circulo(d):
        c = punto(d)
        s.append(f'<circle cx="{c[0]:.1f}" cy="{c[1]:.1f}" r="6" fill="#ffffff" stroke="{LINEA}" stroke-width="1.8"/>')

    def pata():
        q = punto(16)
        for n in (9, -9):
            a = punto(0, n)
            s.append(f'<line x1="{q[0]:.1f}" y1="{q[1]:.1f}" x2="{a[0]:.1f}" y2="{a[1]:.1f}" stroke="{LINEA}" '
                     f'stroke-width="1.8"/>')

    if tipo == "1":
        barra(8), barra(14)
    elif tipo == "01":
        barra(8), circulo(20)
    elif tipo == "N":
        pata(), barra(20)
    elif tipo == "0N":
        pata(), circulo(24)
    return s


def relacion(puntos, inicio, fin, texto, cardinalidad, pos):
    d = " ".join(f"{'M' if i == 0 else 'L'}{x} {y}" for i, (x, y) in enumerate(puntos))
    s = [f'<path d="{d}" fill="none" stroke="{LINEA}" stroke-width="1.6"/>']
    s += marca(puntos[0], puntos[1], inicio) + marca(puntos[-1], puntos[-2], fin)
    return s


def etiqueta(texto, cardinalidad, pos):
    """Nombre y cardinalidad de la relación, con un borde blanco debajo para que se lea sobre las líneas."""
    tx, ty, ancla, *estilo = pos
    if estilo == ["2"]:                  # conector corto entre dos cajas: nombre y cardinalidad en dos líneas
        lineas = [(ty - 22, escape(texto), ""), (ty - 8, cardinalidad, "")]
    elif estilo == ["rot"]:              # junto a una línea vertical: texto girado
        lineas = [(ty, f"{escape(texto)} · {cardinalidad}", f' transform="rotate(-90 {tx} {ty})"')]
    else:
        lineas = [(ty - 3, f"{escape(texto)} · {cardinalidad}", "")]
    s = []
    for y, contenido, giro in lineas:
        base = f'x="{tx}" y="{y}" font-size="12" font-style="italic" text-anchor="{ancla}"{giro}'
        s += [f'<text {base} fill="#ffffff" stroke="#ffffff" stroke-width="5" stroke-linejoin="round">{contenido}</text>',
              f'<text {base} fill="#1e3a8a">{contenido}</text>']
    return s


def generar():
    ancho, alto = 1940, 1760
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}" '
         f'font-family="DejaVu Sans, Arial, sans-serif">',
         '<rect width="100%" height="100%" fill="#ffffff"/>',
         f'<text x="60" y="32" font-size="22" font-weight="bold" fill="{TEXTO}">SmartConnect · Diagrama '
         f'Entidad–Relación v7 (cierre)</text>',
         f'<text x="1880" y="32" font-size="13" fill="{GRIS}" text-anchor="end">Notación pata de gallo · ── 1 '
         f'obligatorio · ─○ opcional · ⋔ muchos</text>']
    for puntos, inicio, fin, texto, card, pos in RELACIONES:      # primero las líneas, debajo de las cajas
        s += relacion(puntos, inicio, fin, texto, card, pos)
    for nombre, (x, y, _, sub, campos) in ENTIDADES.items():
        s += caja(x, y, nombre, sub, campos, nombre in PUNTEADAS)
    for _, _, _, texto, card, pos in RELACIONES:                  # los textos encima de todo
        s += etiqueta(texto, card, pos)
    nx, ny = 60, 1250
    s.append(f'<rect x="{nx}" y="{ny}" width="{ANCHO_CAJA}" height="{30 + 22 * len(NOTA)}" rx="6" fill="#f8fafc" '
             f'stroke="#cbd5e1"/>')
    for i, (estilo, linea) in enumerate(NOTA):
        peso = ' font-weight="bold"' if estilo == "b" else ""
        s.append(f'<text x="{nx + 14}" y="{ny + 26 + 22 * i}" font-size="12.5" fill="{TEXTO}"{peso} '
                 f'xml:space="preserve">{escape(linea)}</text>')
    pie = alto - 52
    s.append(f'<text x="60" y="{pie}" font-size="12.5" fill="{TEXTO}"><tspan font-weight="bold" fill="#b45309">PK</tspan>'
             f' clave primaria  <tspan font-weight="bold" fill="#047857">FK</tspan> clave foránea  '
             f'<tspan font-weight="bold" fill="#7c3aed">UK</tspan> valor único · null = campo opcional · borde '
             f'punteado = entidad prevista para la integración física</text>')
    s.append(f'<text x="60" y="{pie + 24}" font-size="12.5" fill="{GRIS}">v7: medios uid | movil | qr; Dispositivo '
             f'(lector UID), Invitacion (QR de un solo uso), AjusteDuracion (auditoría), duración predeterminada en '
             f'Terreno, rol operador. Cuenta = auth_user de Django.</text>')
    s.append("</svg>")
    return "\n".join(s)


if __name__ == "__main__":
    verificar_con_los_modelos()
    svg = generar()
    destino = RAIZ / "docs" / "diagrama_er_v7.svg"
    destino.write_text(svg, encoding="utf-8")
    print(f"SVG: {destino}")
    try:
        import cairosvg
    except ImportError:
        print("PNG: instala cairosvg (pip install cairosvg) para generarlo.")
    else:
        cairosvg.svg2png(bytestring=svg.encode(), write_to=str(destino.with_suffix(".png")), output_width=2910)
        print(f"PNG: {destino.with_suffix('.png')}")
