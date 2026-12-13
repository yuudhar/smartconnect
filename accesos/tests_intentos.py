"""Operación POST /api/intentos-acceso/ e historial con filtros, orden y paginación."""
import io
from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from personas.models import Persona

from .management.commands.cargar_datos import CLAVE_PRUEBA
from .models import PuntoAcceso, RegistroAcceso

CLAVE = CLAVE_PRUEBA                 # la misma de cargar_datos (CLAVE_PRUEBA del .env o "Hola132!")
URL = "/api/intentos-acceso/"


class Base(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_datos", stdout=io.StringIO())
        cls.p = {x.email.split("@")[0]: x for x in Persona.objects.all()}
        cls.pa = {x.nombre: x for x in PuntoAcceso.objects.all()}

    def entrar(self, username):
        r = APIClient().post("/api/token/", {"username": username, "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")

    def intentar(self, punto, **extra):
        return self.client.post(URL, {"acceso": self.pa[punto].pk, **extra}, format="json")


class OperacionTests(Base):
    def test_residente_autorizado_queda_permitido_y_guardado(self):
        self.entrar("ema")
        antes = timezone.now()
        r = self.intentar("Puerta Casa 7")
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertEqual((j["acceso"], j["resultado"], j["persona_nombre"], j["vivienda"], j["rol"]),
                         (self.pa["Puerta Casa 7"].pk, "permitido", "Ema Fuentes Araya", "EB-C-07", "residente"))
        self.assertEqual(j["motivo"], "Autorización vigente: residente")
        guardado = RegistroAcceso.objects.get(pk=j["id"])           # quedó en la base
        self.assertEqual((guardado.persona, guardado.medio, guardado.resultado), (self.p["ema"], "movil", "permitido"))
        self.assertGreaterEqual(guardado.fecha_hora, antes)          # la fecha la puso el servidor

    def test_residente_sin_permiso_para_ese_acceso_queda_denegado_y_guardado(self):
        self.entrar("ema")
        antes = RegistroAcceso.objects.count()
        r = self.intentar("Portón Principal")                       # de su terreno, pero no lo tiene
        self.assertEqual(r.status_code, 201, r.content)              # 201: el intento SÍ se registró
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Punto de acceso no autorizado"))
        self.assertEqual(RegistroAcceso.objects.count(), antes + 1)

    def test_trabajador_autorizado_sin_vivienda(self):
        self.entrar("sofi")
        r = self.intentar("Hall Torre A")
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["resultado"], r.json()["vivienda"], r.json()["rol"]), ("permitido", None, "trabajador"))

    def test_motivos_de_rechazo(self):
        casos = [
            ("lucas", "Peatonal Norte", "Autorización vencida o revocada"),
            ("pedro", "Peatonal Norte", "Sin autorización en este terreno"),
            ("sofi", "Reja Vehicular", "Punto de acceso no autorizado"),
        ]
        for usuario, punto, motivo in casos:
            with self.subTest(usuario=usuario):
                self.entrar(usuario)
                r = self.intentar(punto)
                self.assertEqual((r.status_code, r.json()["resultado"], r.json()["motivo"]), (201, "denegado", motivo))
        PuntoAcceso.objects.filter(pk=self.pa["Puerta Casa 7"].pk).update(activo=False)
        self.entrar("ema")
        r = self.intentar("Puerta Casa 7")
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Punto de acceso deshabilitado"))

    def test_salida(self):
        self.entrar("ema")
        self.assertEqual(self.intentar("Puerta Casa 7", sentido="salida").json()["sentido"], "salida")

    def test_errores_no_registran_nada(self):
        antes = RegistroAcceso.objects.count()
        self.assertEqual(APIClient().post(URL, {"acceso": 1}, format="json").status_code, 401)   # sin token
        self.entrar("ema")
        self.assertEqual(self.client.post(URL, {}, format="json").status_code, 400)               # falta acceso
        self.assertEqual(self.client.post(URL, {"acceso": "doce"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(URL, {"acceso": 9999}, format="json").status_code, 404)  # no existe
        # El cliente no puede decidir el resultado ni hacerse pasar por otra persona
        for trampa in ({"resultado": "permitido"}, {"persona": self.p["ana"].pk}, {"fecha": "2026-01-01T00:00"}):
            with self.subTest(trampa=trampa):
                r = self.client.post(URL, {"acceso": self.pa["Portón Principal"].pk, **trampa}, format="json")
                self.assertEqual(r.status_code, 400)
                self.assertIn(next(iter(trampa)), r.json())
        self.assertEqual(RegistroAcceso.objects.count(), antes)

    def test_cuenta_sin_persona_no_usa_accesos(self):
        self.entrar("admin")                                         # personal, sin Persona vinculada
        self.assertEqual(self.intentar("Peatonal Norte").status_code, 403)

    def test_nadie_altera_el_historial(self):
        self.entrar("ema")
        intento = self.intentar("Puerta Casa 7").json()
        for usuario in ("ema", "carlos", "admin"):
            self.entrar(usuario)
            for metodo in ("put", "patch", "delete"):
                with self.subTest(usuario=usuario, metodo=metodo):
                    r = getattr(self.client, metodo)(f"{URL}{intento['id']}/", {"resultado": "denegado"}, format="json")
                    self.assertEqual(r.status_code, 405)
        self.assertEqual(RegistroAcceso.objects.get(pk=intento["id"]).resultado, "permitido")


class HistorialTests(Base):
    def test_usuario_comun_solo_ve_lo_suyo_aunque_filtre_por_otro(self):
        self.entrar("ema")
        r = self.client.get(URL).json()
        self.assertEqual({x["persona_nombre"] for x in r["results"]}, {"Ema Fuentes Araya"})
        r = self.client.get(URL, {"persona": self.p["sofi"].pk}).json()      # el filtro no amplía su alcance
        self.assertEqual(r["count"], 0)

    def test_administrador_dos_paginas_ordenadas(self):
        self.entrar("carlos")                                        # 13 intentos en sus terrenos
        p1 = self.client.get(URL).json()
        self.assertEqual((p1["count"], len(p1["results"]), p1["previous"]), (13, 10, None))
        self.assertIsNotNone(p1["next"])
        p2 = self.client.get(URL, {"page": 2}).json()
        self.assertEqual((len(p2["results"]), p2["next"]), (3, None))
        filas = p1["results"] + p2["results"]
        claves = [(x["fecha"], x["id"]) for x in filas]
        self.assertEqual(claves, sorted(claves, reverse=True))      # más reciente primero; id desempata
        self.assertEqual(len({x["id"] for x in filas}), 13)          # sin repetidos entre páginas
        self.assertEqual(len(self.client.get(URL, {"page_size": 5}).json()["results"]), 5)

    def test_filtros_combinados(self):
        self.entrar("carlos")
        r = self.client.get(URL, {"resultado": "denegado", "acceso": self.pa["Peatonal Norte"].pk}).json()
        self.assertTrue(r["count"] >= 1)
        self.assertTrue(all(x["resultado"] == "denegado" and x["acceso_nombre"] == "Peatonal Norte" for x in r["results"]))
        ayer = timezone.localdate() - timedelta(days=1)
        self.assertEqual(self.client.get(URL, {"desde": str(ayer), "hasta": str(ayer)}).json()["count"], 13)
        self.assertEqual(self.client.get(URL, {"desde": str(timezone.localdate())}).json()["count"], 0)
        self.assertEqual(self.client.get(URL, {"persona": self.p["sofi"].pk}).json()["count"], 3)

    def test_filtro_por_dia_usa_la_hora_de_chile(self):
        # 23:30 en Chile ya es el día siguiente en UTC: igual debe contar en su día local (y no en el siguiente).
        self.entrar("carlos")
        dia = timezone.localdate() - timedelta(days=5)
        tarde = timezone.make_aware(timezone.datetime.combine(dia, timezone.datetime.min.time()) + timedelta(hours=23, minutes=30))
        RegistroAcceso.objects.filter(pk=RegistroAcceso.objects.filter(
            punto_acceso__terreno__administrador=self.p["carlos"]).first().pk).update(fecha_hora=tarde)
        self.assertEqual(self.client.get(URL, {"desde": str(dia), "hasta": str(dia)}).json()["count"], 1)
        siguiente = str(dia + timedelta(days=1))
        self.assertEqual(self.client.get(URL, {"desde": siguiente, "hasta": siguiente}).json()["count"], 0)

    def test_filtros_invalidos_400(self):
        self.entrar("carlos")
        for params in ({"desde": "ayer"}, {"resultado": "quizas"}, {"acceso": "x"},
                       {"desde": "2026-12-31", "hasta": "2026-01-01"}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(URL, params).status_code, 400)

    def test_propietario_admin_no_ve_todo_el_terreno(self):
        self.entrar("ana")                                           # propietaria en Los Robles
        personas = {x["persona_nombre"] for x in self.client.get(URL, {"page_size": 100}).json()["results"]}
        self.assertEqual(personas, {"Ana Rojas Pinto", "Benjamín Soto Lagos"})   # no ve a Sofía ni a Lucas
