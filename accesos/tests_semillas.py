"""Comando semillas: ~100 registros por tabla maestra, relaciones válidas, escenarios y sin duplicar."""
import io

from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient, APITestCase

from personas.models import Persona
from viviendas.models import Terreno, Vivienda

from .models import Autorizacion, AutorizacionPunto, PuntoAcceso, RegistroAcceso

CLAVE = "Hola132!"
URL = "/api/intentos-acceso/"


def conteo():
    return {m.__name__: m.objects.count() for m in
            (Persona, Terreno, Vivienda, PuntoAcceso, Autorizacion, AutorizacionPunto, RegistroAcceso, get_user_model())}


class SemillasTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_datos", stdout=io.StringIO())
        cls.base = conteo()
        call_command("semillas", stdout=io.StringIO())
        cls.con_semillas = conteo()

    def entrar(self, username):
        r = APIClient().post("/api/token/", {"username": username, "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")

    def test_unos_100_por_tabla_maestra(self):
        for tabla in ("Persona", "Terreno", "Vivienda", "PuntoAcceso"):
            with self.subTest(tabla=tabla):
                self.assertGreaterEqual(self.con_semillas[tabla] - self.base[tabla], 100)
        self.assertGreaterEqual(self.con_semillas["RegistroAcceso"] - self.base["RegistroAcceso"], 100)

    def test_repetir_no_duplica(self):
        salida = io.StringIO()
        call_command("semillas", stdout=salida)
        self.assertEqual(conteo(), self.con_semillas)
        self.assertIn("no se duplicó nada", salida.getvalue())

    def test_relaciones_validas(self):
        for modelo in (Terreno, Vivienda, PuntoAcceso, Autorizacion, AutorizacionPunto, RegistroAcceso):
            for obj in modelo.objects.filter(pk__gte=1001)[:150]:
                obj.full_clean()                                     # cumple las mismas reglas que la API
        for v in Vivienda.objects.filter(pk__gte=1001):
            self.assertEqual(v.tipo == "departamento", v.edificio_id is not None)
        self.assertFalse(Terreno.objects.filter(pk__gte=1001, administrador__isnull=True).exists())

    def test_escenarios_de_prueba(self):
        self.entrar("residente.demo")                                # residente: solo el acceso principal
        self.assertEqual(self.client.post(URL, {"acceso": 1001}, format="json").json()["resultado"], "permitido")
        r = self.client.post(URL, {"acceso": 1101}, format="json").json()
        self.assertEqual((r["resultado"], r["motivo"]), ("denegado", "Punto de acceso no autorizado"))
        self.entrar("trabajador.demo")                               # trabajador: sin vivienda
        r = self.client.post(URL, {"acceso": 1101}, format="json").json()
        self.assertEqual((r["resultado"], r["vivienda"], r["rol"]), ("permitido", None, "trabajador"))
        self.entrar("sinpermiso.demo")                               # usuario sin autorización
        r = self.client.post(URL, {"acceso": 1001}, format="json").json()
        self.assertEqual((r["resultado"], r["motivo"]), ("denegado", "Sin autorización en este terreno"))

    def test_administrador_demo_ve_solo_sus_terrenos_en_varias_paginas(self):
        self.entrar("admin.demo01")                                  # administra TR-D001 ... TR-D010
        p1 = self.client.get(URL).json()
        self.assertGreater(p1["count"], 100)
        self.assertEqual(len(p1["results"]), 10)
        terrenos = {x["terreno"] for x in self.client.get(URL, {"page_size": 100, "page": 2}).json()["results"]}
        self.assertTrue(terrenos <= {f"Condominio Demo {n:03d}" for n in range(1, 11)})
        self.entrar("admin.demo02")                                  # otro administrador no los ve
        r = self.client.get(URL, {"terreno": 1001}).json()
        self.assertEqual(r["count"], 0)

    def test_las_cuentas_base_no_cambian_lo_que_ven(self):
        self.entrar("carlos")
        self.assertEqual(self.client.get(URL).json()["count"], 13)
        self.assertEqual(self.client.get("/api/viviendas/").json()["count"], 5)
