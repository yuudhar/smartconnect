"""Cierre · Fase C: lector UID (POST /api/accesos/uid/), credenciales RFID y perfil operador."""
import io

from django.core.management import call_command
from rest_framework.test import APIClient, APITestCase

from personas.models import Credencial, Persona

from .management.commands.cargar_datos import CLAVE_PRUEBA, clave_lector
from .models import Autorizacion, Dispositivo, PuntoAcceso, RegistroAcceso, Rol

CLAVE = CLAVE_PRUEBA                 # la misma de cargar_datos (CLAVE_PRUEBA del .env o "Hola132!")
URL = "/api/accesos/uid/"


class Base(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_datos", stdout=io.StringIO())
        cls.p = {x.email.split("@")[0]: x for x in Persona.objects.all()}
        cls.pa = {x.nombre: x for x in PuntoAcceso.objects.all()}

    def lector(self, punto):
        """Cliente autenticado como el lector instalado en `punto` (clave de cargar_datos)."""
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Lector {clave_lector(punto)}")
        return c

    def leer(self, punto, uid, **extra):
        return self.lector(punto).post(URL, {"uid": uid, **extra}, format="json")

    def entrar(self, username, cliente=None):
        r = APIClient().post("/api/token/", {"username": username, "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        (cliente or self.client).credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")


class PruebasObligatoriasUidTests(Base):
    """Las dos pruebas del medio UID: credencial activa y titular autorizado → permitido;
    credencial bloqueada o titular sin permiso → denegado. Siempre con el registro persistido."""

    def test_credencial_activa_y_titular_autorizado_permitido(self):
        r = self.leer("peatonal_norte", "04A1B2C3D4")                 # tarjeta de Ana
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertEqual((j["resultado"], j["medio"], j["persona_nombre"], j["acceso_nombre"], j["uid_recibido"]),
                         ("permitido", "uid", "Ana Rojas Pinto", "Peatonal Norte", "04A1B2C3D4"))
        guardado = RegistroAcceso.objects.get(pk=j["id"])
        self.assertEqual((guardado.persona, guardado.credencial.uid, guardado.medio, guardado.resultado),
                         (self.p["ana"], "04A1B2C3D4", "uid", "permitido"))

    def test_credencial_bloqueada_denegado(self):
        r = self.leer("peatonal_norte", "04A7B8C9D0")                 # tarjeta de Lucas, bloqueada
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Credencial bloqueada"))
        self.assertEqual(RegistroAcceso.objects.get(pk=r.json()["id"]).persona, self.p["lucas"])

    def test_titular_sin_permiso_para_ese_acceso_denegado(self):
        r = self.leer("puerta_casa7", "04C1D2E3F4")                   # Sofi trabaja en Los Robles, no en El Bosque
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Sin autorización en este terreno"))

    def test_trabajador_sin_vivienda_permitido_por_uid(self):
        r = self.leer("hall_a", "04C1D2E3F4")                         # Sofi, trabajadora con acceso al Hall A
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["resultado"], r.json()["rol"], r.json()["vivienda"]), ("permitido", "trabajador", None))

    def test_uid_desconocido_queda_sin_persona(self):
        r = self.leer("peatonal_norte", "04ffffffee")                 # minúsculas: se normaliza
        self.assertEqual(r.status_code, 201)
        j = r.json()
        self.assertEqual((j["resultado"], j["motivo"], j["persona"], j["uid_recibido"]),
                         ("denegado", "Credencial desconocida", None, "04FFFFFFEE"))

    def test_credencial_perdida_y_titular_desactivado(self):
        Credencial.objects.filter(uid="04B7E8F9A0").update(estado="perdida")
        self.assertEqual(self.leer("peatonal_norte", "04B7E8F9A0").json()["motivo"], "Credencial perdida")
        Persona.objects.filter(pk=self.p["ana"].pk).update(activo=False)
        self.assertEqual(self.leer("peatonal_norte", "04A1B2C3D4").json()["motivo"], "Titular desactivado")


class AutenticacionDelLectorTests(Base):
    def test_sin_clave_401_y_no_registra(self):
        antes = RegistroAcceso.objects.count()
        r = APIClient().post(URL, {"uid": "04A1B2C3D4"}, format="json")
        self.assertEqual(r.status_code, 401)
        self.assertIn("Lector", r["WWW-Authenticate"])
        self.assertEqual(RegistroAcceso.objects.count(), antes)

    def test_clave_incorrecta_401(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Lector clave-inventada")
        self.assertEqual(c.post(URL, {"uid": "04A1B2C3D4"}, format="json").status_code, 401)

    def test_lector_desactivado_401(self):
        Dispositivo.objects.filter(punto_acceso__nombre="Peatonal Norte").update(activo=False)
        self.assertEqual(self.leer("peatonal_norte", "04A1B2C3D4").status_code, 401)

    def test_jwt_de_un_residente_no_sirve_para_suplantar_a_otro_titular(self):
        c = APIClient()
        self.entrar("benja", c)                                       # JWT válido de Benja
        antes = RegistroAcceso.objects.count()
        r = c.post(URL, {"uid": "04A1B2C3D4"}, format="json")         # intenta usar la tarjeta de Ana
        self.assertEqual(r.status_code, 401)
        self.assertEqual(RegistroAcceso.objects.count(), antes)

    def test_la_clave_del_lector_no_sirve_en_el_resto_de_la_api(self):
        self.assertEqual(self.lector("peatonal_norte").get("/api/terrenos/").status_code, 401)
        self.assertEqual(self.lector("peatonal_norte").post("/api/accesos/movil/", {"acceso": 1},
                                                            format="json").status_code, 401)


class ContratoDelLectorTests(Base):
    def test_el_acceso_es_el_del_lector(self):
        punto = self.pa["Peatonal Norte"]
        self.assertEqual(self.leer("peatonal_norte", "04A1B2C3D4", acceso=punto.pk).status_code, 201)
        r = self.leer("peatonal_norte", "04A1B2C3D4", acceso=self.pa["Hall Torre B"].pk)
        self.assertEqual(r.status_code, 400)
        self.assertIn("acceso", r.json())

    def test_body_invalido_400(self):
        antes = RegistroAcceso.objects.count()
        for datos in ({}, {"uid": ""}, {"uid": "zz-no-hex"}, {"uid": "04A1B2C3D4", "sentido": "arriba"}):
            with self.subTest(datos=datos):
                self.assertEqual(self.lector("peatonal_norte").post(URL, datos, format="json").status_code, 400)
        self.assertEqual(RegistroAcceso.objects.count(), antes)

    def test_el_lector_no_elige_persona_ni_medio(self):
        for trampa in ({"persona": self.p["ana"].pk}, {"medio": "movil"}, {"resultado": "permitido"}):
            with self.subTest(trampa=trampa):
                r = self.leer("peatonal_norte", "04A7B8C9D0", **trampa)
                self.assertEqual(r.status_code, 400)

    def test_crear_lector_muestra_la_clave_una_vez_y_guarda_solo_el_hash(self):
        salida = io.StringIO()
        call_command("crear_lector", acceso=self.pa["Hall Torre B"].pk, nombre="Lector Hall B", stdout=salida)
        clave = salida.getvalue().split("Uso: Authorization: Lector ")[1].strip()
        lector = Dispositivo.objects.get(nombre="Lector Hall B")
        self.assertNotEqual(lector.clave_hash, clave)
        self.assertEqual(lector.clave_hash, Dispositivo.hash_de(clave))
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Lector {clave}")
        r = c.post(URL, {"uid": "04F3A4B5C6"}, format="json")         # Vale tiene el Hall B
        self.assertEqual((r.status_code, r.json()["resultado"], r.json()["acceso_nombre"]), (201, "permitido", "Hall Torre B"))

    def test_historial_por_medio_uid(self):
        self.leer("peatonal_norte", "04A1B2C3D4")
        self.entrar("ana")
        r = self.client.get("/api/intentos-acceso/", {"medio": "uid", "page_size": 100}).json()
        self.assertTrue(all(x["medio"] == "uid" for x in r["results"]))
        self.assertIn("04A1B2C3D4", [x["uid_recibido"] for x in r["results"]])


class CredencialesTests(Base):
    URL = "/api/credenciales/"

    def test_uid_unico_400(self):
        self.entrar("carlos")                                         # administra Los Robles y El Bosque
        r = self.client.post(self.URL, {"uid": "04a1b2c3d4", "persona": self.p["benja"].pk}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["uid"], ["Ya existe una credencial con este UID."])

    def test_administrador_emite_y_bloquea_y_el_lector_lo_respeta(self):
        self.entrar("carlos")
        r = self.client.post(self.URL, {"uid": "04ABCDEF01", "persona": self.p["benja"].pk, "tipo": "llavero"},
                             format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.leer("peatonal_norte", "04ABCDEF01").json()["resultado"], "permitido")
        r = self.client.patch(f"{self.URL}{r.json()['id']}/", {"estado": "bloqueada"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.leer("peatonal_norte", "04ABCDEF01").json()["motivo"], "Credencial bloqueada")

    def test_estado_no_permitido_y_no_se_reasigna(self):
        self.entrar("carlos")
        cred = Credencial.objects.get(uid="04A1B2C3D4")
        self.assertEqual(self.client.patch(f"{self.URL}{cred.pk}/", {"estado": "rota"}, format="json").status_code, 400)
        r = self.client.patch(f"{self.URL}{cred.pk}/", {"persona": self.p["benja"].pk}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("persona", r.json())

    def test_titular_ve_las_suyas_y_no_las_modifica(self):
        self.entrar("ana")
        r = self.client.get(self.URL).json()
        self.assertEqual(sorted(x["uid"] for x in r["results"]), ["04A1B2C3D4", "04A1B2C3D5"])
        cred = Credencial.objects.get(uid="04A1B2C3D4")
        self.assertEqual(self.client.patch(f"{self.URL}{cred.pk}/", {"estado": "activa"}, format="json").status_code, 403)
        self.assertEqual(self.client.post(self.URL, {"uid": "04AAAA0001", "persona": self.p["ana"].pk},
                                          format="json").status_code, 403)

    def test_no_se_borran(self):
        self.entrar("admin")
        cred = Credencial.objects.get(uid="04A1B2C3D4")
        self.assertEqual(self.client.delete(f"{self.URL}{cred.pk}/").status_code, 405)

    def test_listado_paginado_filtrado_y_ordenado(self):
        self.entrar("admin")
        r = self.client.get(self.URL, {"estado": "activa", "ordering": "-uid"}).json()
        self.assertEqual(r["count"], 8)
        uids = [x["uid"] for x in r["results"]]
        self.assertEqual(uids, sorted(uids, reverse=True))
        self.assertEqual(self.client.get(self.URL, {"estado": "rota"}).status_code, 400)


class OperadorTests(Base):
    """Perfil operador: consulta los maestros de su terreno; no crea ni modifica."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # Olga, operadora de la caseta de Los Robles (la crea el personal; aquí directo en la base)
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user("olga", password=CLAVE)
        cls.olga = Persona.objects.create(rut="16222333-K", nombres="Olga", apellidos="Muñoz Vera",
                                          email="olga@smartconnect.test", usuario=user)
        cls.robles = cls.pa["Peatonal Norte"].terreno
        Autorizacion.objects.create(persona=cls.olga, rol=Rol.objects.get(nombre="operador"), terreno=cls.robles)

    def test_consulta_los_maestros_de_su_terreno(self):
        self.entrar("olga")
        viviendas = self.client.get("/api/viviendas/", {"page_size": 100}).json()
        self.assertEqual(viviendas["count"], 3)                       # las 3 de Los Robles
        puntos = self.client.get("/api/puntos-acceso/", {"page_size": 100}).json()["results"]
        self.assertEqual({x["terreno"] for x in puntos}, {self.robles.pk})
        self.assertEqual(len(puntos), PuntoAcceso.objects.filter(terreno=self.robles).count())
        personas = [x["email"] for x in self.client.get("/api/personas/", {"page_size": 100}).json()["results"]]
        self.assertIn("ana@smartconnect.test", personas)
        self.assertNotIn("ema@smartconnect.test", personas)           # Ema es de El Bosque
        self.assertEqual(self.client.get("/api/terrenos/").json()["count"], 1)
        self.assertGreater(self.client.get("/api/credenciales/").json()["count"], 0)

    def test_no_ve_otro_terreno(self):
        self.entrar("olga")
        casa7 = self.pa["Puerta Casa 7"]
        self.assertEqual(self.client.get(f"/api/puntos-acceso/{casa7.pk}/").status_code, 403)

    def test_no_modifica_nada(self):
        self.entrar("olga")
        punto = self.pa["Peatonal Norte"]
        self.assertEqual(self.client.patch(f"/api/puntos-acceso/{punto.pk}/", {"nombre": "Otro nombre"},
                                           format="json").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/terrenos/{self.robles.pk}/", {"nombre": "Otro nombre"},
                                           format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/puntos-acceso/", {"nombre": "Nueva puerta", "tipo": "peatonal",
                                                                  "terreno": self.robles.pk},
                                          format="json").status_code, 403)
        cred = Credencial.objects.get(uid="04A1B2C3D4")
        self.assertEqual(self.client.patch(f"/api/credenciales/{cred.pk}/", {"estado": "bloqueada"},
                                           format="json").status_code, 403)
        ana = self.p["ana"]
        self.assertEqual(self.client.patch(f"/api/personas/{ana.pk}/", {"telefono": "123"},
                                           format="json").status_code, 403)
