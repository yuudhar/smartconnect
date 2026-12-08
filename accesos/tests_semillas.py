"""Comando semillas: ~100 registros por tabla maestra, relaciones válidas, escenarios y sin duplicar."""
import io

from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient, APITestCase

from personas.models import Credencial, Persona
from viviendas.models import Terreno, Vivienda

from .management.commands.cargar_datos import CLAVE_PRUEBA, clave_lector
from .management.commands.semillas import codigo_demo
from .models import (AjusteDuracion, Autorizacion, AutorizacionPunto, Dispositivo, Invitacion, PuntoAcceso,
                     RegistroAcceso)

CLAVE = CLAVE_PRUEBA                 # la misma de cargar_datos (CLAVE_PRUEBA del .env o "Hola132!")
URL = "/api/intentos-acceso/"


def conteo():
    return {m.__name__: m.objects.count() for m in
            (Persona, Terreno, Vivienda, PuntoAcceso, Autorizacion, AutorizacionPunto, RegistroAcceso, get_user_model(),
             Credencial, Dispositivo, Invitacion, AjusteDuracion)}


class ConSemillas(APITestCase):
    """Datos base + semillas, cargados una vez por clase."""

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


class SemillasTests(ConSemillas):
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


class SemillasCierreTests(ConSemillas):
    """Lo que agrega el cierre: credenciales, lectores, operador, invitaciones e intentos por UID y QR."""

    def lector(self, clave):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Lector {clave_lector(clave)}")
        return c

    def test_credenciales_y_uid_unico(self):
        self.assertGreaterEqual(self.con_semillas["Credencial"] - self.base["Credencial"], 100)
        uids = list(Credencial.objects.values_list("uid", flat=True))
        self.assertEqual(len(uids), len(set(uids)))

    def test_escenarios_uid(self):
        casos = [("principal_d001", "05D0000001", "permitido", "Autorización vigente: residente"),
                 ("servicio_d001", "05D0000002", "permitido", "Autorización vigente: trabajador"),
                 ("principal_d001", "05D0000004", "denegado", "Credencial bloqueada"),
                 ("principal_d001", "05D0000003", "denegado", "Sin autorización en este terreno")]
        for lector, uid, resultado, motivo in casos:
            with self.subTest(uid=uid):
                r = self.lector(lector).post("/api/accesos/uid/", {"uid": uid}, format="json").json()
                self.assertEqual((r["resultado"], r["motivo"]), (resultado, motivo))

    def test_propietario_demo_invita_y_las_de_ejemplo_no_sirven(self):
        self.entrar("propietario.demo")
        r = self.client.post("/api/invitaciones/", {"nombre_invitado": "Amiga Demo", "acceso": 1001}, format="json")
        self.assertEqual((r.status_code, r.json()["duracion_minutos"]), (201, 30))
        self.assertEqual(self.client.get("/api/invitaciones/", {"page_size": 100}).json()["count"], 4)
        for clave, motivo in (("utilizada", "Invitación ya utilizada"), ("revocada", "Invitación revocada"),
                              ("vencida", "Invitación vencida")):
            with self.subTest(clave=clave):
                c = APIClient().post("/api/accesos/invitacion/", {"codigo_qr": codigo_demo(clave), "acceso": 1001},
                                     format="json").json()
                self.assertEqual((c["resultado"], c["motivo"]), ("denegado", motivo))
        self.assertFalse(Invitacion.objects.filter(codigo__in=[codigo_demo(k) for k in ("utilizada", "revocada",
                                                                                       "vencida")],
                                                   estado="vigente", vence_en__gt="2026-12-01").exists())

    def test_duracion_auditada_en_tr_d002(self):
        self.assertEqual(Terreno.objects.get(pk=1002).duracion_invitacion_minutos, 45)
        self.entrar("admin.demo01")
        r = self.client.get("/api/ajustes-duracion/", {"terreno": 1002}).json()["results"]
        self.assertEqual((r[0]["cambiado_por"], r[0]["anterior_minutos"], r[0]["nuevo_minutos"]),
                         ("admin.demo01", 30, 45))

    def test_operador_demo_solo_consulta_tr_d001(self):
        self.entrar("operador.demo")
        self.assertEqual([x["codigo"] for x in self.client.get("/api/terrenos/").json()["results"]], ["TR-D001"])
        self.assertEqual(self.client.get("/api/puntos-acceso/").json()["count"], 2)
        self.assertEqual(self.client.patch("/api/puntos-acceso/1001/", {"nombre": "Otro nombre"},
                                           format="json").status_code, 403)

    def test_historial_con_los_tres_medios(self):
        self.entrar("admin.demo01")
        for medio in ("uid", "movil", "qr"):
            with self.subTest(medio=medio):
                self.assertGreater(self.client.get(URL, {"medio": medio, "terreno": 1001}).json()["count"], 0)
