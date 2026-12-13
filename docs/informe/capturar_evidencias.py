"""Captura las evidencias del informe contra una URL (local o AWS) y las escribe en Markdown.

    python docs/informe/capturar_evidencias.py --base https://54-12-34-56.sslip.io --sufijo-lectores <CLAVE_LECTORES>
    python docs/informe/capturar_evidencias.py --base http://127.0.0.1:8000            (local: sufijo "local")

Requiere los datos de `cargar_datos --reset` y `semillas`. Pide la contraseña de las cuentas de prueba por
teclado (o la toma de la variable SMARTCONNECT_CLAVE). Solo usa la biblioteca estándar de Python.

Cada prueba muestra solicitud, respuesta y, si se creó un intento, el registro persistido. En el archivo NO
quedan contraseñas, tokens, claves de lector ni códigos QR: se reemplazan por «oculto». Al terminar se revocan
las invitaciones que hayan quedado vigentes y la duración predeterminada vuelve a 30, así no queda ningún
código activo. Escribe docs/informe/evidencias_<etiqueta>.md y termina con error si algo no dio lo esperado.
"""
import argparse
import getpass
import json
import os
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

OCULTAR = {"access", "refresh", "password", "codigo_qr"}
CARPETA = Path(__file__).resolve().parent

# Claves que usa el informe para citar evidencias ([[ev:clave]] → número). Valor: inicio del título de la prueba.
REFERENCIAS = {
    "info": "Información del proyecto", "login": "Login: obtener", "refresh": "Renovar el access",
    "con_token": "Ruta protegida con token", "sin_token": "Ruta protegida sin token", "token_malo": "Token inválido",
    "uid_ok": "UID permitido", "uid_bloqueada": "UID denegado: tarjeta bloqueada", "uid_sin_permiso": "UID denegado: titular",
    "movil_ok": "Móvil permitido", "movil_no": "Móvil denegado", "inv_crear": "Ana (propietaria administradora) invita",
    "qr_ok": "QR permitido", "qr_reuso": "QR denegado", "trab_uid": "Trabajadora sin vivienda (Sofía) en Hall Torre A, por UID",
    "trab_movil": "Trabajadora sin vivienda (Sofía) en Hall Torre A, por móvil", "inv_detalle": "Detalle de la invitación usada",
    "inv_duracion_cliente": "El cliente no puede imponer", "inv_403": "Invitar por un acceso",
    "inv2": "Segunda invitación", "qr_otra_puerta": "Puerta distinta", "qr_puerta_ok": "La misma invitación en la puerta",
    "qr_desconocido": "Código desconocido", "inv3": "Tercera invitación", "revocar": "Ana revoca su invitación",
    "qr_revocada": "Canje de la invitación revocada", "qr_vencida": "Canje de una invitación vencida",
    "inv4": "Cuarta invitación", "ajuste_403": "La solicitante no ajusta", "ajuste_ok": "El administrador ajusta a 60",
    "ajuste_0": "Duración inválida", "ajuste_usada": "Ajustar una invitación ya utilizada",
    "predeterminada": "El administrador cambia la duración predeterminada", "inv_45": "Nueva invitación: sale con 45",
    "auditoria": "Auditoría de la duración", "crud_crear": "CRUD · crear", "crud_detalle": "CRUD · detalle",
    "crud_patch": "CRUD · modificar", "crud_borrar": "CRUD · eliminar", "crud_404": "CRUD · el punto eliminado",
    "edificios": "Edificios del terreno", "maestro_personas": "Los otros maestros disponibles: personas",
    "maestro_viviendas": "Los otros maestros disponibles: viviendas", "asignar": "Asignación: Ana asigna", "asignar_dup": "Asignación duplicada",
    "asignar_403": "Asignar en una vivienda", "asignar_revocar": "Ana revoca la asignación",
    "registro": "Registro público", "verificar": "El administrador verifica", "activar": "El administrador activa",
    "llave": "Llave: Ana entrega", "qr_png": "Imagen QR de la invitación", "historial_p1": "Historial del administrador: página 1",
    "historial_p2": "Historial: página 2", "orden_asc": "Terrenos por nombre ascendente",
    "orden_desc": "Terrenos por nombre descendente", "alcance": "Ema solo ve", "movil_401": "Móvil sin token",
    "lector_401": "Lector con clave incorrecta", "jwt_uid_401": "JWT de un residente", "uid_400": "UID con formato",
    "medio_400": "El cliente intenta elegir", "uid_repetido": "Credencial con UID repetido",
    "nombre_corto": "Nombre de menos de 3", "403": "Residente modifica", "404_objeto": "Objeto inexistente",
    "404_ruta": "Ruta inexistente", "404_acceso": "Acceso inexistente",
}


class Cliente:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.tokens = {}

    def pedir(self, metodo, ruta, datos=None, auth=None, accept="application/json"):
        req = urllib.request.Request(self.base + ruta, method=metodo,
                                     data=json.dumps(datos).encode() if datos is not None else None,
                                     headers={"Content-Type": "application/json", "Accept": accept})
        if auth:
            req.add_header("Authorization", auth)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), e.read()


def ocultar(valor):
    if isinstance(valor, dict):
        return {k: ("«oculto»" if k in OCULTAR and v else ocultar(v)) for k, v in valor.items()}
    if isinstance(valor, list):
        return [ocultar(v) for v in valor]
    return valor


def recortar(valor, max_items=3):
    """Los listados paginados se muestran con sus primeros registros (count, next y previous completos)."""
    if isinstance(valor, dict) and isinstance(valor.get("results"), list) and len(valor["results"]) > max_items:
        copia = dict(valor)
        copia["results"] = valor["results"][:max_items] + [f"… {len(valor['results']) - max_items} más en esta página"]
        return copia
    return valor


class Evidencias:
    def __init__(self, cliente, clave, sufijo):
        self.c, self.clave, self.sufijo = cliente, clave, sufijo
        self.md, self.fallas, self.n, self.titulos = [], [], 0, []
        self.invitaciones, self.admin_terreno = [], None
        self.vars = {}

    # ---------------------------------------------------------------- ayudantes
    def lector(self, punto):
        return f"Lector lector-{punto}-{self.sufijo}"

    def login(self, usuario):
        estado, _, cuerpo = self.c.pedir("POST", "/api/token/", {"username": usuario, "password": self.clave})
        if estado != 200:
            raise SystemExit(f"Login de {usuario} falló ({estado}). Revisa la contraseña y que estén cargados los datos.")
        return "Bearer " + json.loads(cuerpo)["access"]

    def seccion(self, titulo, texto=""):
        self.md += [f"\n### {titulo}\n"] + ([texto, ""] if texto else [])

    def prueba(self, titulo, metodo, ruta, datos=None, auth=None, como=None, esperado=201, nota="",
               persistido=None, guardar=None, accept="application/json"):
        """Ejecuta una petición, la documenta y la compara con el código esperado."""
        self.n += 1
        self.titulos.append(titulo)
        estado, tipo, cuerpo = self.c.pedir(metodo, ruta, datos, auth, accept)
        ok = estado == esperado
        if not ok:
            self.fallas.append(f"{self.n}. {titulo}: HTTP {estado}, se esperaba {esperado}")
        try:
            j = json.loads(cuerpo) if cuerpo else None
        except ValueError:
            j = None
        if guardar and isinstance(j, dict):
            for var, clave in guardar.items():
                self.vars[var] = j.get(clave)
                if var.startswith("inv") and j.get(clave):
                    self.invitaciones.append(j[clave])          # para revocarlas al final
        cabecera = "sin autenticación"
        if auth and como:
            secreto = f"«token de {como}»" if auth.startswith("Bearer") else f"«clave del lector {como}»"
            cabecera = f"`Authorization: {auth.split()[0]} {secreto}`"
        elif auth:
            cabecera = f"`Authorization: {auth}` (valor inventado)"
        self.md += [f"**{self.n}. {titulo}** {'✔' if ok else '✘'}", "",
                    f"Solicitud: `{metodo} {self.c.base}{ruta}` · {cabecera}"]
        if nota:
            self.md += ["", nota]
        if accept != "application/json":
            self.md += ["", f"Encabezado `Accept: {accept}`"]
        if datos is not None:
            self.md += ["", "```json", json.dumps(ocultar(datos), ensure_ascii=False), "```"]
        self.md += ["", f"Respuesta: **HTTP {estado}** (esperado {esperado})"]
        if j is not None:
            self.md += ["", "```json", json.dumps(recortar(ocultar(j)), ensure_ascii=False), "```"]
        elif cuerpo:
            self.md += ["", f"`{tipo}`, {len(cuerpo)} bytes"]
        # El canje QR responde "intento_id"; UID y móvil responden el intento completo ("id" + "medio").
        intento_id = (j.get("intento_id") or (j.get("id") if "medio" in j else None)) if isinstance(j, dict) else None
        if persistido and intento_id:
            e2, _, c2 = self.c.pedir("GET", f"/api/intentos-acceso/{intento_id}/", auth=persistido[1])
            self.md += ["", f"Registro persistido: `GET {self.c.base}/api/intentos-acceso/{intento_id}/` "
                            f"(como {persistido[0]}) → **HTTP {e2}**", "", "```json",
                        json.dumps(ocultar(json.loads(c2)), ensure_ascii=False), "```"]
            if e2 != 200:
                self.fallas.append(f"{self.n}. registro persistido de «{titulo}»: HTTP {e2}")
        self.md.append("")
        return j

    # ---------------------------------------------------------------- recorrido
    def ejecutar(self):
        """Corre todas las pruebas; pase lo que pase, al final no deja invitaciones vigentes."""
        try:
            self.recorrido()
        finally:
            self.limpiar()

    def limpiar(self):
        if not self.admin_terreno:
            return
        for inv in self.invitaciones:                       # las ya usadas o revocadas responden 400: se ignora
            try:
                self.c.pedir("POST", f"/api/invitaciones/{inv}/revocar/", auth=self.admin_terreno)
            except OSError as e:
                print(f"No se pudo revocar la invitación {inv}: {e}. Revócala a mano.")
        try:
            self.c.pedir("POST", "/api/terrenos/1/duracion-invitaciones/", {"duracion_minutos": 30}, self.admin_terreno)
        except OSError as e:
            print(f"No se pudo volver la duración a 30: {e}")

    def recorrido(self):
        ana, carlos, ema, sofi, admin = (self.login(u) for u in ("ana", "carlos", "ema", "sofi", "admin"))
        self.admin_terreno = carlos
        admin_carlos = ("carlos, administrador de los terrenos", carlos)

        self.seccion("Información del proyecto y JWT")
        self.prueba("Información del proyecto (pública)", "GET", "/api/info/", esperado=200)
        login = self.prueba("Login: obtener el JWT", "POST", "/api/token/", {"username": "ana", "password": self.clave},
                            esperado=200)
        self.prueba("Renovar el access con el refresh", "POST", "/api/token/refresh/",
                    {"refresh": login["refresh"]} if login else {}, esperado=200)
        self.prueba("Ruta protegida con token", "GET", "/api/terrenos/", auth=ana, como="ana", esperado=200)
        self.prueba("Ruta protegida sin token → 401", "GET", "/api/terrenos/", esperado=401)
        self.prueba("Token inválido → 401", "GET", "/api/terrenos/", auth="Bearer token-inventado", esperado=401)

        self.seccion("Maestros y operación", "CRUD completo de un maestro (puntos de acceso), consulta de edificios, "
                     "asignación de una persona a una vivienda, registro con aprobación y llave del propietario.")
        self.prueba("CRUD · crear un punto de acceso (administrador del terreno)", "POST", "/api/puntos-acceso/",
                    {"nombre": "Portón Oeste", "tipo": "vehicular", "terreno": 1}, carlos, "carlos", guardar={"punto": "id"})
        self.prueba("CRUD · detalle del punto creado", "GET", f"/api/puntos-acceso/{self.vars.get('punto')}/", auth=carlos,
                    como="carlos", esperado=200)
        self.prueba("CRUD · modificar el punto (PATCH)", "PATCH", f"/api/puntos-acceso/{self.vars.get('punto')}/",
                    {"nombre": "Portón Poniente"}, carlos, "carlos", esperado=200)
        self.prueba("CRUD · eliminar el punto", "DELETE", f"/api/puntos-acceso/{self.vars.get('punto')}/", auth=carlos,
                    como="carlos", esperado=204)
        self.prueba("CRUD · el punto eliminado ya no existe → 404", "GET", f"/api/puntos-acceso/{self.vars.get('punto')}/",
                    auth=carlos, como="carlos", esperado=404)
        self.prueba("Los otros maestros disponibles: personas", "GET", "/api/personas/?page_size=3", auth=carlos,
                    como="carlos", esperado=200)
        self.prueba("Los otros maestros disponibles: viviendas", "GET", "/api/viviendas/?page_size=3", auth=carlos,
                    como="carlos", esperado=200)
        self.prueba("Edificios del terreno (solo lectura)", "GET", "/api/edificios/", auth=carlos, como="carlos",
                    esperado=200)
        self.prueba("Asignación: Ana asigna a Lucas como residente de A-102", "POST", "/api/asignaciones/",
                    {"persona": 8, "vivienda": 2, "rol": "residente", "puntos_acceso": [1, 7]}, ana, "ana",
                    guardar={"asig": "id"})
        self.prueba("Asignación duplicada → 400 (no cambia la base)", "POST", "/api/asignaciones/",
                    {"persona": 8, "vivienda": 2, "rol": "residente"}, ana, "ana", esperado=400)
        self.prueba("Asignar en una vivienda que Ana no administra (B-201) → 403", "POST", "/api/asignaciones/",
                    {"persona": 4, "vivienda": 3, "rol": "residente"}, ana, "ana", esperado=403)
        self.prueba("Ana revoca la asignación", "POST", f"/api/asignaciones/{self.vars.get('asig')}/revocar/", auth=ana,
                    como="ana", esperado=200)
        self.prueba("Registro público: Marta pide arrendar A-102 (queda pendiente)", "POST", "/api/registro/",
                    {"username": "marta", "password": self.clave, "rut": "18765432-7", "nombres": "Marta",
                     "apellidos": "Lillo Rojas", "email": "marta@smartconnect.test", "telefono": "+56 9 8888 8888",
                     "vivienda": "LR-A-102", "rol": "arrendatario"}, guardar={"marta": "id"})
        self.prueba("El administrador verifica el documento de Marta", "PATCH", f"/api/personas/{self.vars.get('marta')}/",
                    {"documento_verificado": True}, carlos, "carlos", esperado=200)
        self.prueba("El administrador activa la cuenta de Marta", "POST",
                    f"/api/personas/{self.vars.get('marta')}/activar/", auth=carlos, como="carlos", esperado=200)
        self.prueba("Llave: Ana entrega una llave de A-101 a Rosa", "POST", "/api/llaves/",
                    {"vivienda": 1, "username": "rosa", "password": self.clave, "rut": "15111222-6", "nombres": "Rosa",
                     "apellidos": "Campos Neira", "email": "rosa@smartconnect.test"}, ana, "ana")

        self.seccion("Seis pruebas del negocio", "Cada intento válido responde **201** con `permitido` o `denegado` "
                     "y queda guardado; se muestra el registro leído desde el historial.")
        self.prueba("UID permitido: tarjeta activa de Ana (titular autorizado) en Peatonal Norte", "POST",
                    "/api/accesos/uid/", {"uid": "04A1B2C3D4"}, self.lector("peatonal-norte"), "Peatonal Norte",
                    persistido=admin_carlos)
        self.prueba("UID denegado: tarjeta bloqueada de Lucas", "POST", "/api/accesos/uid/", {"uid": "04A7B8C9D0"},
                    self.lector("peatonal-norte"), "Peatonal Norte", persistido=admin_carlos)
        self.prueba("UID denegado: titular sin permiso (Sofía en la Puerta Casa 7)", "POST", "/api/accesos/uid/",
                    {"uid": "04C1D2E3F4"}, self.lector("puerta-casa7"), "Puerta Casa 7", persistido=admin_carlos)
        self.prueba("Móvil permitido: Ema (JWT) en la Puerta Casa 7", "POST", "/api/accesos/movil/", {"acceso": 10},
                    ema, "ema", persistido=admin_carlos)
        self.prueba("Móvil denegado: Ema en el Portón Principal (no es su puerta)", "POST", "/api/accesos/movil/",
                    {"acceso": 8}, ema, "ema", persistido=admin_carlos)
        inv = self.prueba("Ana (propietaria administradora) invita a Camila por Peatonal Norte", "POST",
                          "/api/invitaciones/", {"nombre_invitado": "Camila Soto", "acceso": 1}, ana, "ana",
                          nota="La respuesta trae `codigo_qr`; aquí se oculta.", guardar={"inv1": "id", "cod1": "codigo_qr"})
        self.prueba("Imagen QR de la invitación (PNG; contiene el mismo codigo_qr)", "GET",
                    f"/api/invitaciones/{self.vars.get('inv1')}/qr/", auth=ana, como="ana", esperado=200,
                    accept="image/png", nota="La imagen no se incluye: contiene un código vigente en ese momento.")
        self.prueba("QR permitido: canje público (sin JWT); la respuesta muestra quién es y quién lo invitó", "POST", "/api/accesos/invitacion/",
                    {"codigo_qr": self.vars.get("cod1"), "acceso": 1}, persistido=admin_carlos)
        self.prueba("QR denegado: segundo canje del mismo código", "POST", "/api/accesos/invitacion/",
                    {"codigo_qr": self.vars.get("cod1"), "acceso": 1}, persistido=admin_carlos)
        self.prueba("Trabajadora sin vivienda (Sofía) en Hall Torre A, por UID → permitido", "POST",
                    "/api/accesos/uid/", {"uid": "04C1D2E3F4"}, self.lector("hall-a"), "Hall Torre A",
                    persistido=admin_carlos)
        self.prueba("Trabajadora sin vivienda (Sofía) en Hall Torre A, por móvil → permitido", "POST",
                    "/api/accesos/movil/", {"acceso": 4}, sofi, "sofi", persistido=admin_carlos)

        self.seccion("Invitaciones: duración, puerta distinta, revocación y vencimiento")
        self.prueba("Detalle de la invitación usada: emisión + 30 min y estado utilizada", "GET",
                    f"/api/invitaciones/{inv and inv.get('id')}/", auth=ana, como="ana", esperado=200)
        self.prueba("El cliente no puede imponer la duración → 400", "POST", "/api/invitaciones/",
                    {"nombre_invitado": "Camila Soto", "acceso": 1, "duracion_minutos": 600}, ana, "ana", esperado=400)
        self.prueba("Invitar por un acceso que Ana no administra (Hall Torre B) → 403", "POST", "/api/invitaciones/",
                    {"nombre_invitado": "Camila Soto", "acceso": 5}, ana, "ana", esperado=403)
        self.prueba("Segunda invitación (Pablo)", "POST", "/api/invitaciones/",
                    {"nombre_invitado": "Pablo Díaz", "acceso": 1}, ana, "ana", guardar={"inv2": "id", "cod2": "codigo_qr"})
        self.prueba("Puerta distinta (Reja Vehicular) → denegado, no consume", "POST", "/api/accesos/invitacion/",
                    {"codigo_qr": self.vars.get("cod2"), "acceso": 2}, persistido=admin_carlos)
        self.prueba("La misma invitación en la puerta correcta → permitido", "POST", "/api/accesos/invitacion/",
                    {"codigo_qr": self.vars.get("cod2"), "acceso": 1})
        self.prueba("Código desconocido → denegado sin persona", "POST", "/api/accesos/invitacion/",
                    {"codigo_qr": "0" * 64, "acceso": 1}, persistido=admin_carlos)
        self.prueba("Tercera invitación (Rocío) para revocar", "POST", "/api/invitaciones/",
                    {"nombre_invitado": "Rocío Pérez", "acceso": 1}, ana, "ana", guardar={"inv3": "id", "cod3": "codigo_qr"})
        self.prueba("Ana revoca su invitación", "POST", f"/api/invitaciones/{self.vars.get('inv3')}/revocar/",
                    auth=ana, como="ana", esperado=200)
        self.prueba("Canje de la invitación revocada → denegado", "POST", "/api/accesos/invitacion/",
                    {"codigo_qr": self.vars.get("cod3"), "acceso": 1})
        self.prueba("Canje de una invitación vencida (semillas, TR-D001) → denegado", "POST", "/api/accesos/invitacion/",
                    {"codigo_qr": "484852a4060a98d255480a7ecddb4a12a385ee190d223acea7dfc1d1eb9e2fbf", "acceso": 1001},
                    nota="Invitación de ejemplo creada por `semillas` ya vencida (ningún código de semillas queda vigente).")
        self.prueba("Cuarta invitación (Tomás) para ajustar", "POST", "/api/invitaciones/",
                    {"nombre_invitado": "Tomás Ruiz", "acceso": 1}, ana, "ana", guardar={"inv4": "id"})
        self.prueba("La solicitante no ajusta la duración → 403", "PATCH",
                    f"/api/invitaciones/{self.vars.get('inv4')}/duracion/", {"duracion_minutos": 60}, ana, "ana",
                    esperado=403)
        self.prueba("El administrador ajusta a 60 min: misma emisión, nuevo vencimiento", "PATCH",
                    f"/api/invitaciones/{self.vars.get('inv4')}/duracion/", {"duracion_minutos": 60}, carlos, "carlos",
                    esperado=200)
        self.prueba("Duración inválida (0) → 400", "PATCH", f"/api/invitaciones/{self.vars.get('inv4')}/duracion/",
                    {"duracion_minutos": 0}, carlos, "carlos", esperado=400)
        self.prueba("Ajustar una invitación ya utilizada → 400", "PATCH",
                    f"/api/invitaciones/{self.vars.get('inv1')}/duracion/", {"duracion_minutos": 60}, carlos, "carlos",
                    esperado=400)
        self.prueba("El administrador cambia la duración predeterminada de Los Robles a 45", "POST",
                    "/api/terrenos/1/duracion-invitaciones/", {"duracion_minutos": 45}, carlos, "carlos", esperado=200)
        self.prueba("Nueva invitación: sale con 45 minutos", "POST", "/api/invitaciones/",
                    {"nombre_invitado": "Javiera Leiva", "acceso": 1}, ana, "ana", guardar={"inv5": "id"})
        self.prueba("Auditoría de la duración: quién, cuándo, anterior y nuevo", "GET",
                    "/api/ajustes-duracion/?terreno=1&ordering=-fecha_hora", auth=carlos, como="carlos", esperado=200)

        self.seccion("Historial, paginación y ordenamiento")
        self.prueba("Historial del administrador: página 1", "GET", "/api/intentos-acceso/", auth=carlos,
                    como="carlos", esperado=200)
        self.prueba("Historial: página 2", "GET", "/api/intentos-acceso/?page=2", auth=carlos, como="carlos",
                    esperado=200)
        self.prueba("Terrenos por nombre ascendente", "GET", "/api/terrenos/?ordering=nombre", auth=carlos,
                    como="carlos", esperado=200)
        self.prueba("Terrenos por nombre descendente", "GET", "/api/terrenos/?ordering=-nombre", auth=carlos,
                    como="carlos", esperado=200)
        self.prueba("Ema solo ve sus propios intentos (aunque filtre por otra persona)", "GET",
                    "/api/intentos-acceso/?persona=4", auth=ema, como="ema", esperado=200)

        self.seccion("Validaciones y errores")
        self.prueba("Móvil sin token → 401", "POST", "/api/accesos/movil/", {"acceso": 10}, esperado=401)
        self.prueba("Lector con clave incorrecta → 401", "POST", "/api/accesos/uid/", {"uid": "04A1B2C3D4"},
                    "Lector clave-inventada", esperado=401)
        self.prueba("JWT de un residente en el endpoint UID → 401 (no suplanta titulares)", "POST", "/api/accesos/uid/",
                    {"uid": "04A1B2C3D4"}, ema, "ema", esperado=401)
        self.prueba("UID con formato inválido → 400", "POST", "/api/accesos/uid/", {"uid": "no-es-hex"},
                    self.lector("peatonal-norte"), "Peatonal Norte", esperado=400)
        self.prueba("El cliente intenta elegir el medio → 400", "POST", "/api/accesos/movil/",
                    {"acceso": 10, "medio": "uid"}, ema, "ema", esperado=400)
        self.prueba("Credencial con UID repetido → 400", "POST", "/api/credenciales/",
                    {"uid": "04a1b2c3d4", "persona": 3}, carlos, "carlos", esperado=400)
        self.prueba("Nombre de menos de 3 caracteres → 400", "POST", "/api/terrenos/",
                    {"codigo": "TR-AB", "nombre": "AB", "direccion": "Calle 1", "administrador": 1}, admin,
                    "admin (personal de SmartConnect)", esperado=400)
        self.prueba("Residente modifica un terreno → 403", "PATCH", "/api/terrenos/1/", {"nombre": "Otro"}, ema, "ema",
                    esperado=403)
        self.prueba("Objeto inexistente → 404", "GET", "/api/terrenos/99999/", auth=carlos, como="carlos", esperado=404)
        self.prueba("Ruta inexistente → 404 (handler404 con DEBUG=False)", "GET", "/api/no-existe/", esperado=404)
        self.prueba("Acceso inexistente en un intento → 404", "POST", "/api/accesos/movil/", {"acceso": 99999}, ema,
                    "ema", esperado=404)



def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--base", required=True, help="URL base, ej. https://54-12-34-56.sslip.io")
    a.add_argument("--sufijo-lectores", default="local", help="CLAVE_LECTORES del servidor (local: 'local')")
    a.add_argument("--etiqueta", help="nombre del archivo de salida (por defecto: local o aws)")
    o = a.parse_args()
    etiqueta = o.etiqueta or ("local" if "127.0.0.1" in o.base or "localhost" in o.base else "aws")
    clave = os.environ.get("SMARTCONNECT_CLAVE") or getpass.getpass("Contraseña de las cuentas de prueba: ")
    ev = Evidencias(Cliente(o.base), clave, o.sufijo_lectores)
    ev.ejecutar()
    total = ev.n
    encabezado = [f"Evidencias capturadas el {datetime.now().astimezone():%d-%m-%Y %H:%M (%z)} contra `{o.base}` "
                  f"con `docs/informe/capturar_evidencias.py`. {total - len(ev.fallas)} de {total} respuestas "
                  "con el código esperado. Contraseñas, tokens, claves de lector y códigos QR aparecen como «oculto».", ""]
    destino = CARPETA / f"evidencias_{etiqueta}.md"
    destino.write_text("\n".join(encabezado + ev.md) + "\n", encoding="utf-8")
    numeros = {}
    for clave, inicio in REFERENCIAS.items():
        n = next((i for i, t in enumerate(ev.titulos, 1) if t.startswith(inicio)), None)
        if n is None:
            raise SystemExit(f"La referencia {clave} no coincide con ninguna prueba")
        numeros[clave] = n
    destino.with_suffix(".json").write_text(json.dumps(numeros, indent=1) + "\n", encoding="utf-8")
    print(f"{total - len(ev.fallas)}/{total} OK → {destino}")
    if ev.fallas:
        raise SystemExit("Fallas:\n  " + "\n  ".join(ev.fallas))


if __name__ == "__main__":
    main()
