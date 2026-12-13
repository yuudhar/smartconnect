"""Cierre · Fase A: /api/info/, paginación y ordenamiento en todos los listados, errores JSON y nombres válidos."""
import io

from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from accesos.management.commands.cargar_datos import CLAVE_PRUEBA

CLAVE = CLAVE_PRUEBA                 # la misma de cargar_datos (CLAVE_PRUEBA del .env o "Hola132!")

LISTADOS = ["/api/personas/", "/api/terrenos/", "/api/edificios/", "/api/viviendas/", "/api/puntos-acceso/",
            "/api/asignaciones/", "/api/llaves/", "/api/intentos-acceso/"]


class Base(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_datos", stdout=io.StringIO())

    def entrar(self, username):
        r = APIClient().post("/api/token/", {"username": username, "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")


class InfoTests(Base):
    def test_info_es_publica_y_devuelve_un_objeto(self):
        r = APIClient().get("/api/info/")
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual(set(datos), {"autor", "asignatura", "proyecto", "descripcion", "version"})
        self.assertEqual(datos["autor"], ["Matías Cavieres Mora", "Matías Quiroz Nuñez"])
        self.assertEqual((datos["asignatura"], datos["proyecto"], datos["version"]),
                         ("Programación Back End", "SmartConnect", "1.0"))

    def test_info_no_falla_con_un_token_malo(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer token-inventado")
        self.assertEqual(c.get("/api/info/").status_code, 200)     # es pública: no revisa el token


class ErroresJsonTests(Base):
    @override_settings(DEBUG=False)
    def test_ruta_inexistente_responde_404_en_json(self):
        for ruta in ("/api/no-existe/", "/no-existe/", "/api/terrenos/1/no-existe/"):
            with self.subTest(ruta=ruta):
                r = self.client.get(ruta)
                self.assertEqual(r.status_code, 404)
                self.assertEqual(r["Content-Type"], "application/json")
                self.assertIn("no existe", r.json()["detail"])

    def test_objeto_inexistente_responde_404_en_json(self):
        self.entrar("admin")
        for url in ("/api/terrenos/9999/", "/api/personas/9999/", "/api/intentos-acceso/9999/"):
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 404)
                self.assertIn("detail", r.json())

    def test_401_y_400_tambien_son_json(self):
        r = APIClient().get("/api/terrenos/")
        self.assertEqual((r.status_code, "detail" in r.json()), (401, True))
        self.entrar("admin")
        r = self.client.post("/api/terrenos/", {}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("codigo", r.json())                         # el error dice qué campo falta


class PaginacionTests(Base):
    def test_todos_los_listados_estan_paginados(self):
        self.entrar("admin")
        for url in LISTADOS:
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(set(r.json()), {"count", "next", "previous", "results"})

    def test_dos_paginas_sin_repetir_ni_saltar(self):
        self.entrar("admin")
        p1 = self.client.get("/api/personas/", {"page_size": 5}).json()
        p2 = self.client.get("/api/personas/", {"page_size": 5, "page": 2}).json()
        self.assertEqual((p1["count"], len(p1["results"]), len(p2["results"])), (8, 5, 3))
        self.assertIsNone(p1["previous"])
        self.assertIsNotNone(p1["next"])
        self.assertIsNone(p2["next"])
        ids = [x["id"] for x in p1["results"] + p2["results"]]
        self.assertEqual(len(set(ids)), 8)

    def test_pagina_inexistente_404(self):
        self.entrar("admin")
        self.assertEqual(self.client.get("/api/terrenos/", {"page": 99}).status_code, 404)

    def test_el_alcance_se_aplica_antes_de_paginar(self):
        self.entrar("ema")
        r = self.client.get("/api/personas/", {"page_size": 100}).json()
        self.assertEqual(r["count"], 1)                           # solo ella, aunque pida 100


class OrdenamientoTests(Base):
    def nombres(self, url, **params):
        return [x["nombre"] for x in self.client.get(url, params).json()["results"]]

    def test_ascendente_y_descendente(self):
        self.entrar("admin")
        asc = self.nombres("/api/terrenos/", ordering="nombre")
        self.assertEqual(asc, sorted(asc))
        self.assertEqual(self.nombres("/api/terrenos/", ordering="-nombre"), asc[::-1])

    def test_orden_predeterminado_por_id(self):
        self.entrar("admin")
        ids = [x["id"] for x in self.client.get("/api/viviendas/").json()["results"]]
        self.assertEqual(ids, sorted(ids))

    def test_desempate_estable_por_id(self):
        self.entrar("admin")
        filas = []
        for pagina in (1, 2, 3, 4):           # 10 puntos, de a 3: tipo repetido en varias filas
            filas += self.client.get("/api/puntos-acceso/", {"ordering": "tipo", "page_size": 3,
                                                             "page": pagina}).json()["results"]
        self.assertEqual(len(filas), 10)
        self.assertEqual(len({x["id"] for x in filas}), 10)       # ninguna repetida ni saltada
        claves = [(x["tipo"], x["id"]) for x in filas]
        self.assertEqual(claves, sorted(claves))                  # dentro del mismo tipo, por id

    def test_historial_mas_reciente_primero_o_al_reves(self):
        self.entrar("carlos")
        nuevo = [x["fecha"] for x in self.client.get("/api/intentos-acceso/").json()["results"]]
        viejo = [x["fecha"] for x in self.client.get("/api/intentos-acceso/", {"ordering": "fecha"}).json()["results"]]
        self.assertEqual(nuevo, sorted(nuevo, reverse=True))
        self.assertEqual(viejo, sorted(viejo))

    def test_atributo_no_permitido_400(self):
        self.entrar("admin")
        r = self.client.get("/api/personas/", {"ordering": "usuario__password"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("ordering", r.json())


class NombresValidosTests(Base):
    def test_nombres_de_menos_de_tres_caracteres_400(self):
        self.entrar("admin")
        casos = [
            ("/api/terrenos/", {"codigo": "TR-AB", "nombre": "AB", "direccion": "Calle 1", "administrador": 1}, "nombre"),
            ("/api/puntos-acceso/", {"nombre": " P ", "tipo": "peatonal", "terreno": 1}, "nombre"),
            ("/api/personas/", {"rut": "18765432-7", "nombres": "Al", "apellidos": "Lillo",
                                "email": "al@smartconnect.test"}, "nombres"),
        ]
        for url, datos, campo in casos:
            with self.subTest(url=url):
                r = self.client.post(url, datos, format="json")
                self.assertEqual(r.status_code, 400)
                self.assertIn(campo, r.json())
