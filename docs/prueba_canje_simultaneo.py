"""Prueba de canje simultáneo de un QR: N peticiones al mismo tiempo con el MISMO código → solo 1 permitida.

Solo usa la biblioteca estándar de Python (no hay que instalar nada):

    python docs/prueba_canje_simultaneo.py --base http://127.0.0.1:8000 --usuario ana --acceso 1
    python docs/prueba_canje_simultaneo.py --base https://TU-DOMINIO --usuario ana --acceso 1 --veces 10

Pide la contraseña por teclado (no queda en el historial de la terminal). Crea una invitación nueva como ese
usuario, lanza los canjes en paralelo y muestra cada respuesta. El código completo no se imprime.
"""
import argparse
import getpass
import json
import threading
import urllib.error
import urllib.request


def pedir(metodo, url, datos=None, token=None):
    req = urllib.request.Request(url, method=metodo, data=json.dumps(datos).encode() if datos is not None else None,
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--base", required=True, help="URL base, ej. http://127.0.0.1:8000")
    a.add_argument("--usuario", required=True, help="propietario administrador o administrador del terreno")
    a.add_argument("--acceso", type=int, required=True, help="id del acceso de la invitación")
    a.add_argument("--veces", type=int, default=5, help="canjes simultáneos (por defecto 5)")
    o = a.parse_args()
    base = o.base.rstrip("/")

    estado, login = pedir("POST", f"{base}/api/token/", {"username": o.usuario, "password": getpass.getpass()})
    if estado != 200:
        raise SystemExit(f"Login falló ({estado}): {login}")
    estado, inv = pedir("POST", f"{base}/api/invitaciones/", {"nombre_invitado": "Prueba Simultánea",
                                                             "acceso": o.acceso}, login["access"])
    if estado != 201:
        raise SystemExit(f"No se pudo crear la invitación ({estado}): {inv}")
    print(f"Invitación {inv['id']} creada (vence {inv['vence_en']}). Lanzando {o.veces} canjes a la vez...")

    resultados, barrera = [], threading.Barrier(o.veces)

    def canjear(n):
        barrera.wait()                                  # todos salen en el mismo instante
        estado, r = pedir("POST", f"{base}/api/accesos/invitacion/", {"codigo_qr": inv["codigo_qr"], "acceso": o.acceso})
        resultados.append((n, estado, r.get("resultado"), r.get("motivo"), r.get("intento_id")))

    hilos = [threading.Thread(target=canjear, args=(n,)) for n in range(1, o.veces + 1)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    for n, estado, resultado, motivo, intento in sorted(resultados):
        print(f"  petición {n}: HTTP {estado} · {resultado} · {motivo} · intento {intento}")
    permitidos = sum(1 for r in resultados if r[2] == "permitido")
    print(f"Permitidos: {permitidos} de {o.veces}  →  {'OK: un solo uso' if permitidos == 1 else 'ERROR'}")


if __name__ == "__main__":
    main()
