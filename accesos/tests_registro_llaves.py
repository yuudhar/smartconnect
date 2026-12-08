"""Registro con aprobación del administrador, llaves del propietario administrador e historial de accesos."""
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from personas.models import Persona
from personas.serializers import dv_rut
from viviendas.models import Terreno, Vivienda

from .management.commands.cargar_datos import CLAVE_PRUEBA
from .models import Autorizacion, AutorizacionPunto, PuntoAcceso, RegistroAcceso

CLAVE = CLAVE_PRUEBA                 # la misma de cargar_datos (CLAVE_PRUEBA del .env o "Hola132!")
CLAVE_NUEVA = "Hola132!"


def rut(numero):
    return f"{numero}-{dv_rut(str(numero))}"


class Base(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_datos", stdout=io.StringIO())
        cls.p = {x.email.split("@")[0]: x for x in Persona.objects.all()}
        cls.robles = Terreno.objects.get(codigo="TR-ROBLES")
        cls.bosque = Terreno.objects.get(codigo="TR-BOSQUE")
        cls.v = {x.codigo: x for x in Vivienda.objects.all()}
        cls.pa = {x.nombre: x for x in PuntoAcceso.objects.all()}

    def entrar(self, username, clave=CLAVE):
        r = APIClient().post("/api/token/", {"username": username, "password": clave}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")

    def login(self, username, clave=CLAVE_NUEVA):
        return APIClient().post("/api/token/", {"username": username, "password": clave}, format="json").status_code

    def conteo(self):
        return (Persona.objects.count(), get_user_model().objects.count(), Autorizacion.objects.count(),
                AutorizacionPunto.objects.count(), Persona.objects.filter(activo=True).count())


class RegistroTests(Base):
    def datos(self, **cambios):
        d = {"username": "marta", "password": CLAVE_NUEVA, "rut": "18765432-7", "nombres": "Marta",
             "apellidos": "Lillo Rojas", "email": "marta@smartconnect.test", "telefono": "+56 9 8888 8888",
             "vivienda": "LR-A-102", "rol": "arrendatario"}
        d.update(cambios)
        return d

    def registrar(self, **cambios):
        r = APIClient().post("/api/registro/", self.datos(**cambios), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return Persona.objects.get(pk=r.json()["id"])

    def test_registro_sin_token_queda_pendiente_y_no_puede_entrar(self):
        r = APIClient().post("/api/registro/", self.datos(), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertEqual((j["activo"], j["documento_verificado"], j["rut"]), (False, False, "18.765.432-7"))
        self.assertEqual(j["solicitud"], {"id": j["solicitud"]["id"], "vivienda": "LR-A-102",
                                          "terreno": "Condominio Los Robles", "rol": "arrendatario"})
        persona = Persona.objects.get(pk=j["id"])
        self.assertFalse(persona.usuario.is_active)
        solicitud = persona.autorizaciones.get()
        self.assertEqual((solicitud.activa, solicitud.otorgada_por, solicitud.puntos.count()), (False, None, 0))
        self.assertNotIn("password", j)
        self.assertEqual(self.login("marta"), 401)          # pendiente: no puede hacer login

    def test_rechazos_del_registro_no_cambian_la_base(self):
        antes = self.conteo()
        casos = [
            {"rut": "18765432-1"},                              # dígito verificador
            {"rut": self.p["ana"].rut},                         # RUT repetido
            {"username": "ana"},                                # usuario ocupado
            {"username": "ANA"},                                # sin distinguir mayúsculas
            {"email": "ana@smartconnect.test"},                 # email repetido
            {"password": "12345678"},                           # clave débil (solo números)
            {"password": "corta"},                              # menos de 8 caracteres
            {"vivienda": "NO-EXISTE"},
            {"rol": "trabajador"},                              # rol del terreno
            {"rol": "invitado"},                                # las llaves solo las entrega el propietario
            {"rol": "propietario_admin"},                       # A-102 ya tiene propietaria administradora
            {"nombres": "   "},
        ]
        for cambio in casos:
            with self.subTest(cambio=cambio):
                r = APIClient().post("/api/registro/", self.datos(**cambio), format="json")
                self.assertEqual(r.status_code, 400, r.content)
                self.assertIn(next(iter(cambio)), r.json())
        self.assertEqual(self.conteo(), antes)

    def test_administrador_verifica_documento_y_activa(self):
        marta = self.registrar()
        self.entrar("carlos")                                   # administra Los Robles
        self.assertIn(marta.pk, [x["id"] for x in self.client.get("/api/personas/", {"activo": "false"}).json()["results"]])
        url = f"/api/personas/{marta.pk}/"
        r = self.client.post(url + "activar/")
        self.assertEqual(r.status_code, 400)                    # sin documento verificado no se activa
        self.assertIn("documento_verificado", r.json())
        r = self.client.patch(url, {"documento_verificado": True}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.client.post(url + "activar/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["activo"])
        self.assertEqual(r.json()["vinculos"][0]["vigente"], True)
        s = marta.autorizaciones.get()
        self.assertEqual((s.activa, s.otorgada_por, s.fecha_inicio), (True, self.p["carlos"], timezone.localdate()))
        # Por defecto: entradas comunes del terreno, hall de su torre y la puerta de su depto
        self.assertEqual(sorted(s.puntos.values_list("nombre", flat=True)),
                         ["Hall Torre A", "Peatonal Norte", "Portón Sur", "Puerta A-102", "Reja Vehicular"])
        self.assertEqual(self.login("marta"), 200)
        self.assertEqual(self.client.post(url + "activar/").status_code, 400)   # ya estaba activa

    def test_activar_con_puntos_elegidos_y_rechazo_sin_cambios(self):
        marta = self.registrar()
        Persona.objects.filter(pk=marta.pk).update(documento_verificado=True)
        self.entrar("carlos")
        url = f"/api/personas/{marta.pk}/activar/"
        malo = [self.pa["Peatonal Norte"].pk, self.pa["Puerta A-101"].pk]   # la puerta de otro depto
        r = self.client.post(url, {"puntos_acceso": malo}, format="json")
        self.assertEqual(r.status_code, 400, r.content)
        marta.refresh_from_db()
        self.assertFalse(marta.activo)
        s = marta.autorizaciones.get()
        self.assertEqual((s.activa, s.puntos.count()), (False, 0))           # nada quedó a medias
        self.assertEqual(self.client.post(url, {"puntos_acceso": "1"}, format="json").status_code, 400)
        bien = [self.pa["Peatonal Norte"].pk, self.pa["Puerta A-102"].pk]
        r = self.client.post(url, {"puntos_acceso": bien}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(sorted(marta.autorizaciones.get().puntos.values_list("pk", flat=True)), sorted(bien))

    def test_quien_no_puede_verificar_ni_activar(self):
        marta = self.registrar()
        url = f"/api/personas/{marta.pk}/"
        self.entrar("ana")                                      # propietaria, no administra el terreno
        self.assertEqual(self.client.patch(url, {"documento_verificado": True}, format="json").status_code, 403)
        self.assertEqual(self.client.post(url + "activar/").status_code, 403)
        self.entrar("pedro")
        self.assertEqual(self.client.get(url).status_code, 403)
        # Administrador de OTRO terreno
        Terreno.objects.filter(pk=self.bosque.pk).update(administrador=self.p["pedro"])
        self.assertEqual(self.client.post(url + "activar/").status_code, 403)
        # El personal sí puede
        Persona.objects.filter(pk=marta.pk).update(documento_verificado=True)
        self.entrar("admin")
        self.assertEqual(self.client.post(url + "activar/").status_code, 200)

    def test_una_persona_no_verifica_su_propio_documento(self):
        self.entrar("ema")
        r = self.client.patch(f"/api/personas/{self.p['ema'].pk}/", {"documento_verificado": False}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_propietario_admin_de_vivienda_nueva(self):
        nueva = Vivienda.objects.create(codigo="EB-C-09", tipo="casa", numero="9", terreno=self.bosque)
        dueno = self.registrar(username="tomas", email="tomas@smartconnect.test", rut=rut(15222333),
                               vivienda="EB-C-09", rol="propietario_admin")
        otro = self.registrar(username="rita", email="rita@smartconnect.test", rut=rut(14333444),
                              vivienda="EB-C-09", rol="propietario_admin")
        Persona.objects.filter(pk__in=[dueno.pk, otro.pk]).update(documento_verificado=True)
        self.entrar("carlos")
        self.assertEqual(self.client.post(f"/api/personas/{dueno.pk}/activar/").status_code, 200)
        r = self.client.post(f"/api/personas/{otro.pk}/activar/")
        self.assertEqual(r.status_code, 400)                    # ya hay un propietario administrador
        self.assertIn("rol", r.json())
        self.assertEqual(sorted(dueno.autorizaciones.get().puntos.values_list("nombre", flat=True)),
                         ["Peatonal El Bosque", "Portón Principal"])   # casa sin puerta propia
        self.assertEqual(nueva.autorizaciones.filter(activa=True).count(), 1)


class DesactivarTests(Base):
    def test_administrador_desactiva_y_reactiva(self):
        ema = self.p["ema"]
        self.entrar("carlos")
        r = self.client.post(f"/api/personas/{ema.pk}/desactivar/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(r.json()["activo"])
        self.assertEqual(self.login("ema", CLAVE), 401)         # sin login
        self.assertEqual(self.client.post(f"/api/personas/{ema.pk}/desactivar/").status_code, 400)
        self.assertEqual(self.client.post(f"/api/personas/{ema.pk}/activar/").status_code, 200)
        self.assertEqual(self.login("ema", CLAVE), 200)
        self.assertTrue(ema.autorizaciones.get().activa)        # su asignación no se tocó

    def test_reglas_para_desactivar(self):
        self.entrar("carlos")
        self.assertEqual(self.client.post(f"/api/personas/{self.p['carlos'].pk}/desactivar/").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/personas/{self.p['ema'].pk}/", {"activo": False},
                                           format="json").status_code, 403)   # se usa /desactivar/
        # Pedro pasa a administrar El Bosque: Benja también vive en Los Robles, que Pedro no administra
        Terreno.objects.filter(pk=self.bosque.pk).update(administrador=self.p["pedro"])
        self.entrar("pedro")
        r = self.client.post(f"/api/personas/{self.p['benja'].pk}/desactivar/")
        self.assertEqual(r.status_code, 403)
        self.assertIn("otro terreno", r.json()["detail"])
        self.assertEqual(self.client.post(f"/api/personas/{self.p['carlos'].pk}/desactivar/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/personas/{self.p['ema'].pk}/desactivar/").status_code, 200)
        self.entrar("ana")                                      # no administra terrenos
        self.assertEqual(self.client.post(f"/api/personas/{self.p['benja'].pk}/desactivar/").status_code, 403)
        self.assertTrue(Persona.objects.get(pk=self.p["benja"].pk).activo)

    def test_el_personal_desactiva_con_patch_y_se_bloquea_la_cuenta(self):
        self.entrar("admin")
        r = self.client.patch(f"/api/personas/{self.p['lucas'].pk}/", {"activo": False}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(get_user_model().objects.get(username="lucas").is_active)


class LlaveTests(Base):
    def datos(self, **cambios):
        d = {"vivienda": self.v["LR-A-101"].pk, "username": "rosa", "password": CLAVE_NUEVA, "rut": rut(15111222),
             "nombres": "Rosa", "apellidos": "Campos Neira", "email": "rosa@smartconnect.test"}
        d.update(cambios)
        return d

    def test_propietaria_entrega_llave_sin_aprobacion(self):
        self.entrar("ana")
        r = self.client.post("/api/llaves/", self.datos(), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertEqual((j["rol"], j["vivienda_codigo"], j["otorgada_por_nombre"], j["username"], j["vigente"]),
                         ("invitado", "LR-A-101", "Ana Rojas Pinto", "rosa", True))
        ana_a101 = Autorizacion.objects.get(persona=self.p["ana"], vivienda=self.v["LR-A-101"])
        self.assertEqual(sorted(j["puntos_acceso"]), sorted(ana_a101.puntos.values_list("pk", flat=True)))
        rosa = Persona.objects.get(email="rosa@smartconnect.test")
        self.assertEqual((rosa.activo, rosa.documento_verificado, rosa.usuario.is_active), (True, False, True))
        self.assertEqual(self.login("rosa"), 200)               # entra altiro, sin el administrador
        self.entrar("rosa", CLAVE_NUEVA)
        self.assertEqual([x["codigo"] for x in self.client.get("/api/viviendas/").json()["results"]], ["LR-A-101"])
        self.assertEqual(self.client.post("/api/llaves/", self.datos(username="otra"), format="json").status_code, 403)

    def test_llave_con_puntos_elegidos_y_vencimiento(self):
        self.entrar("ana")
        fin = timezone.localdate() + timedelta(days=7)
        puntos = [self.pa["Peatonal Norte"].pk, self.pa["Puerta A-101"].pk]
        r = self.client.post("/api/llaves/", self.datos(puntos_acceso=puntos, fecha_fin=str(fin)), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((sorted(r.json()["puntos_acceso"]), r.json()["fecha_fin"]), (sorted(puntos), str(fin)))

    def test_rechazos_de_llaves_no_cambian_la_base(self):
        antes = self.conteo()
        self.assertEqual(APIClient().post("/api/llaves/", self.datos(), format="json").status_code, 401)
        self.entrar("ana")
        self.assertEqual(self.client.post("/api/llaves/", self.datos(vivienda=self.v["LR-B-201"].pk),
                                          format="json").status_code, 403)            # no es su vivienda
        for cambio, campo in [
            ({"puntos_acceso": [self.pa["Hall Torre B"].pk]}, "puntos_acceso"),        # ella no tiene ese acceso
            ({"puntos_acceso": [self.pa["Puerta A-102"].pk]}, "puntos_acceso"),        # puerta de otro depto
            ({"puntos_acceso": [self.pa["Peatonal El Bosque"].pk]}, "puntos_acceso"),  # otro terreno
            ({"puntos_acceso": []}, "puntos_acceso"),
            ({"fecha_fin": str(timezone.localdate() - timedelta(days=1))}, "fecha_fin"),
            ({"rut": self.p["benja"].rut}, "rut"),
            ({"username": "benja"}, "username"),
            ({"password": "87654321"}, "password"),                          # solo números
        ]:
            with self.subTest(cambio=cambio):
                r = self.client.post("/api/llaves/", self.datos(**cambio), format="json")
                self.assertEqual(r.status_code, 400, r.content)
                self.assertIn(campo, r.json())
        self.entrar("benja")                                    # arrendatario de A-101
        self.assertEqual(self.client.post("/api/llaves/", self.datos(), format="json").status_code, 403)
        # Sin autoridad responde 403 aunque los datos estén repetidos: no revela si el RUT o el email existen
        r = self.client.post("/api/llaves/", self.datos(rut=self.p["ana"].rut, email="ana@smartconnect.test"), format="json")
        self.assertEqual(r.status_code, 403)
        self.entrar("ema")                                      # residente: no administra viviendas
        self.assertEqual(self.client.post("/api/llaves/", self.datos(), format="json").status_code, 403)
        self.assertEqual(self.conteo(), antes)

    def test_revocar_llave_y_listados(self):
        self.entrar("ana")
        llave = self.client.post("/api/llaves/", self.datos(), format="json").json()
        self.assertEqual([x["id"] for x in self.client.get("/api/llaves/").json()["results"]], [llave["id"]])
        self.entrar("vale")
        self.assertEqual(self.client.get("/api/llaves/").json()["results"], [])
        self.assertEqual(self.client.get(f"/api/llaves/{llave['id']}/").status_code, 403)
        self.entrar("carlos")                                   # administrador del terreno: la ve
        self.assertEqual(self.client.get(f"/api/llaves/{llave['id']}/").status_code, 200)
        self.entrar("ana")
        r = self.client.post(f"/api/asignaciones/{llave['id']}/revocar/")
        self.assertEqual((r.status_code, r.json()["activa"]), (200, False))
        self.entrar("rosa", CLAVE_NUEVA)                        # la cuenta sigue, pero ya no abre nada
        self.assertEqual(self.client.get("/api/viviendas/").json()["results"], [])
        self.assertEqual(self.client.get("/api/puntos-acceso/").json()["results"], [])


class HistorialAlcanceTests(Base):
    """Quién ve qué en GET /api/intentos-acceso/ (las pruebas de la operación están en tests_intentos.py)."""

    URL = "/api/intentos-acceso/"

    def todos(self, **params):
        r = self.client.get(self.URL, {"page_size": 100, **params})
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()["results"]

    def ids(self, **params):
        return [x["id"] for x in self.todos(**params)]

    def test_sin_token_401(self):
        self.assertEqual(APIClient().get(self.URL).status_code, 401)

    def test_cada_uno_ve_lo_que_le_corresponde(self):
        total = RegistroAcceso.objects.count()
        for usuario, esperado in [("admin", total), ("carlos", total), ("ema", 3), ("lucas", 2)]:
            with self.subTest(usuario=usuario):
                self.entrar(usuario)
                self.assertEqual(len(self.ids()), esperado)
        self.entrar("pedro")                                    # lo suyo + lo de Ema, a quien él le dio acceso
        self.assertEqual({x["persona_nombre"] for x in self.todos()}, {"Pedro Fuentes Vidal", "Ema Fuentes Araya"})
        self.entrar("ana")                                      # lo suyo + su arrendatario Benja en A-101
        self.assertEqual({(x["persona_nombre"], x["vivienda"]) for x in self.todos()},
                         {("Ana Rojas Pinto", "LR-A-101"), ("Benjamín Soto Lagos", "LR-A-101")})
        ajeno = RegistroAcceso.objects.filter(persona=self.p["sofi"]).first()
        self.assertEqual(self.client.get(f"{self.URL}{ajeno.pk}/").status_code, 403)
        desconocido = RegistroAcceso.objects.get(uid_recibido="04FFFFFFFF")
        self.assertNotIn(desconocido.pk, self.ids())            # sin persona: solo el administrador

    def test_filtros_del_administrador(self):
        self.entrar("carlos")
        r = self.todos(resultado="denegado")
        self.assertTrue(r and all(x["resultado"] == "denegado" for x in r))
        self.assertEqual({x["persona_nombre"] for x in self.todos(persona=self.p["sofi"].pk)}, {"Sofía Díaz Morales"})
        ayer = str(timezone.localdate() - timedelta(days=1))
        self.assertEqual(len(self.todos(desde=ayer, hasta=ayer)), RegistroAcceso.objects.count())

    def test_el_dueno_monitorea_los_movimientos_de_su_llave(self):
        self.entrar("ana")
        llave = self.client.post("/api/llaves/", LlaveTests.datos(self), format="json").json()
        self.entrar("rosa", CLAVE_NUEVA)                        # Rosa usa su llave: entra y sale
        self.client.post(self.URL, {"acceso": self.pa["Peatonal Norte"].pk}, format="json")
        self.client.post(self.URL, {"acceso": self.pa["Puerta A-101"].pk, "sentido": "salida"}, format="json")
        self.entrar("ana")
        r = self.todos(autorizacion=llave["id"])
        self.assertEqual([(x["acceso_nombre"], x["sentido"], x["rol"], x["otorgada_por"]) for x in r],
                         [("Puerta A-101", "salida", "invitado", "Ana Rojas Pinto"),
                          ("Peatonal Norte", "entrada", "invitado", "Ana Rojas Pinto")])
        self.entrar("vale")                                     # otra propietaria no los ve
        self.assertEqual(self.todos(autorizacion=llave["id"]), [])


class BloqueoConTokenTests(Base):
    """Bloquear una cuenta corta su token en el acto (aunque no haya vencido); permitirla lo devuelve."""

    def test_bloquear_y_permitir_desde_la_api(self):
        r = APIClient().post("/api/token/", {"username": "ana", "password": CLAVE}, format="json")
        access, refresh = r.json()["access"], r.json()["refresh"]
        ana = APIClient()
        ana.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(ana.get("/api/viviendas/").status_code, 200)

        self.entrar("carlos")                                   # administrador de Los Robles
        self.assertEqual(self.client.post(f"/api/personas/{self.p['ana'].pk}/desactivar/").status_code, 200)
        self.assertEqual(ana.get("/api/viviendas/").status_code, 401)        # su token ya no sirve
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": refresh}, format="json").status_code, 401)
        self.assertEqual(self.login("ana", CLAVE), 401)                      # tampoco puede volver a entrar

        self.assertEqual(self.client.post(f"/api/personas/{self.p['ana'].pk}/activar/").status_code, 200)
        self.assertEqual(self.login("ana", CLAVE), 200)
        self.assertEqual(ana.get("/api/viviendas/").status_code, 200)        # permitida otra vez
