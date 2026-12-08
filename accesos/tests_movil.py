"""Cierre · Fase B: acceso móvil POST /api/accesos/movil/ y medio uid/movil/qr decidido por el servidor."""
import io

from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from personas.models import Persona

from .management.commands.cargar_datos import CLAVE_PRUEBA
from .decision import RANGO_CERCANIA_M
from .models import PuntoAcceso, RegistroAcceso

CLAVE = CLAVE_PRUEBA                 # la misma de cargar_datos (CLAVE_PRUEBA del .env o "Hola132!")
URL = "/api/accesos/movil/"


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


class PruebasObligatoriasMovilTests(Base):
    """Las dos pruebas del medio móvil: con permiso → permitido; sin permiso para esa puerta → denegado."""

    def test_usuario_con_jwt_y_permiso_queda_permitido_y_guardado(self):
        self.entrar("ema")
        antes = timezone.now()
        r = self.intentar("Puerta Casa 7")
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertEqual((j["resultado"], j["medio"], j["persona_nombre"], j["motivo"]),
                         ("permitido", "movil", "Ema Fuentes Araya", "Autorización vigente: residente"))
        guardado = RegistroAcceso.objects.get(pk=j["id"])           # el registro persistido
        self.assertEqual((guardado.persona, guardado.punto_acceso, guardado.medio, guardado.resultado),
                         (self.p["ema"], self.pa["Puerta Casa 7"], "movil", "permitido"))
        self.assertGreaterEqual(guardado.fecha_hora, antes)          # fecha y hora del servidor

    def test_usuario_con_jwt_sin_permiso_para_esa_puerta_queda_denegado_y_guardado(self):
        self.entrar("ema")
        antes = RegistroAcceso.objects.count()
        r = self.intentar("Portón Principal")
        self.assertEqual(r.status_code, 201, r.content)              # el intento SÍ se registró
        j = r.json()
        self.assertEqual((j["resultado"], j["medio"], j["motivo"]), ("denegado", "movil", "Punto de acceso no autorizado"))
        self.assertEqual(RegistroAcceso.objects.count(), antes + 1)
        self.assertEqual(RegistroAcceso.objects.get(pk=j["id"]).persona, self.p["ema"])

    def test_trabajador_autorizado_sin_vivienda(self):
        self.entrar("sofi")
        r = self.intentar("Hall Torre A")
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["resultado"], r.json()["vivienda"], r.json()["rol"]), ("permitido", None, "trabajador"))


class CercaniaSimuladaTests(Base):
    def test_dentro_del_rango(self):
        self.entrar("ema")
        r = self.intentar("Puerta Casa 7", distancia_m=12.5)
        self.assertEqual((r.status_code, r.json()["resultado"], r.json()["distancia_m"]), (201, "permitido", "12.50"))

    def test_fuera_del_rango_se_deniega_aunque_tenga_permiso(self):
        self.entrar("ema")
        r = self.intentar("Puerta Casa 7", distancia_m=RANGO_CERCANIA_M + 1)
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Fuera del rango de cercanía"))

    def test_distancia_negativa_400(self):
        self.entrar("ema")
        self.assertEqual(self.intentar("Puerta Casa 7", distancia_m=-3).status_code, 400)


class ErroresMovilTests(Base):
    def test_sin_token_401_y_no_registra(self):
        antes = RegistroAcceso.objects.count()
        r = APIClient().post(URL, {"acceso": self.pa["Puerta Casa 7"].pk}, format="json")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(RegistroAcceso.objects.count(), antes)

    def test_body_invalido_400_y_acceso_inexistente_404(self):
        self.entrar("ema")
        antes = RegistroAcceso.objects.count()
        self.assertEqual(self.client.post(URL, {}, format="json").status_code, 400)
        self.assertEqual(self.client.post(URL, {"acceso": "doce"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(URL, {"acceso": 99999}, format="json").status_code, 404)
        self.assertEqual(RegistroAcceso.objects.count(), antes)      # errores: no son intentos

    def test_el_cliente_no_elige_medio_ni_persona(self):
        self.entrar("ema")
        antes = RegistroAcceso.objects.count()
        for trampa in ({"medio": "uid"}, {"medio": "qr"}, {"persona": self.p["ana"].pk},
                       {"uid_recibido": "04A1B2C3D4"}, {"resultado": "permitido"}):
            with self.subTest(trampa=trampa):
                r = self.intentar("Portón Principal", **trampa)
                self.assertEqual(r.status_code, 400)
                self.assertIn(next(iter(trampa)), r.json())
        self.assertEqual(RegistroAcceso.objects.count(), antes)

    def test_get_no_permitido(self):
        self.entrar("ema")
        self.assertEqual(self.client.get(URL).status_code, 405)


class MedioEnHistorialTests(Base):
    def test_datos_iniciales_usan_uid_y_movil(self):
        self.assertEqual(set(RegistroAcceso.objects.values_list("medio", flat=True)), {"uid", "movil"})

    def test_filtrar_por_medio(self):
        self.entrar("carlos")
        for medio in ("uid", "movil"):
            with self.subTest(medio=medio):
                r = self.client.get("/api/intentos-acceso/", {"medio": medio, "page_size": 100}).json()
                self.assertGreater(r["count"], 0)
                self.assertTrue(all(x["medio"] == medio for x in r["results"]))
        self.assertEqual(self.client.get("/api/intentos-acceso/", {"medio": "rfid"}).status_code, 400)

    def test_la_ruta_anterior_registra_como_movil(self):
        self.entrar("ema")
        r = self.client.post("/api/intentos-acceso/", {"acceso": self.pa["Puerta Casa 7"].pk}, format="json")
        self.assertEqual((r.status_code, r.json()["medio"]), (201, "movil"))
