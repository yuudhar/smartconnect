"""Cierre · Fase D: invitaciones QR (crear, ver el código y el QR, canje público de un solo uso, revocar,
duración configurable con auditoría)."""
import io
import threading
import unittest
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from rest_framework.throttling import ScopedRateThrottle

from personas.models import Persona
from viviendas.models import Terreno

from .management.commands.cargar_datos import CLAVE_PRUEBA
from .invitaciones import imagen_qr
from .models import AjusteDuracion, Invitacion, PuntoAcceso, RegistroAcceso

CLAVE = CLAVE_PRUEBA                 # la misma de cargar_datos (CLAVE_PRUEBA del .env o "Hola132!")
URL = "/api/invitaciones/"
CANJE = "/api/accesos/invitacion/"
CONTRATO = {"id", "nombre_invitado", "acceso", "duracion_minutos", "vence_en", "link_qr", "codigo_qr"}


class Base(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_datos", stdout=io.StringIO())
        cls.p = {x.email.split("@")[0]: x for x in Persona.objects.all()}
        cls.pa = {x.nombre: x for x in PuntoAcceso.objects.all()}
        cls.robles = Terreno.objects.get(nombre="Condominio Los Robles")

    def setUp(self):
        cache.clear()                    # el límite de intentos del canje se guarda en la caché

    def entrar(self, username):
        r = APIClient().post("/api/token/", {"username": username, "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")

    def invitar(self, quien="ana", punto="Peatonal Norte", nombre="Camila Soto"):
        self.entrar(quien)
        r = self.client.post(URL, {"nombre_invitado": nombre, "acceso": self.pa[punto].pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def canjear(self, codigo, punto="Peatonal Norte"):
        return APIClient().post(CANJE, {"codigo_qr": codigo, "acceso": self.pa[punto].pk}, format="json")


class CrearInvitacionTests(Base):
    def test_crear_con_30_minutos_y_el_contrato(self):
        antes = timezone.now()
        j = self.invitar()
        self.assertEqual(set(j), CONTRATO)
        self.assertEqual((j["nombre_invitado"], j["acceso"], j["duracion_minutos"]),
                         ("Camila Soto", self.pa["Peatonal Norte"].pk, 30))
        inv = Invitacion.objects.get(pk=j["id"])
        self.assertEqual(inv.vence_en - inv.emitida_en, timedelta(minutes=30))
        self.assertGreaterEqual(inv.emitida_en, antes)                 # la emisión la pone el servidor
        self.assertEqual((inv.solicitante, inv.nombre_invitado), (self.p["ana"], "Camila Soto"))   # por separado
        self.assertRegex(j["codigo_qr"], r"^[0-9a-f]{64}$")
        self.assertTrue(j["link_qr"].startswith("http") and j["link_qr"].endswith(f"/api/invitaciones/{j['id']}/qr/"))

    def test_el_cliente_no_impone_la_duracion_ni_el_codigo(self):
        self.entrar("ana")
        for trampa in ({"duracion_minutos": 600}, {"vence_en": "2030-01-01T00:00:00Z"}, {"codigo_qr": "abc"},
                       {"estado": "vigente"}, {"solicitante": self.p["carlos"].pk}):
            with self.subTest(trampa=trampa):
                r = self.client.post(URL, {"nombre_invitado": "Camila Soto", "acceso": self.pa["Peatonal Norte"].pk,
                                           **trampa}, format="json")
                self.assertEqual(r.status_code, 400)
                self.assertIn(next(iter(trampa)), r.json())
        self.assertFalse(Invitacion.objects.exists())

    def test_quien_puede_invitar(self):
        casos = [
            ("ana", "Peatonal Norte", 201),      # propietaria administradora con ese acceso
            ("ana", "Puerta A-102", 201),        # su otra vivienda
            ("carlos", "Portón Sur", 201),       # administrador del terreno
            ("ana", "Hall Torre B", 403),        # no tiene ese acceso
            ("ana", "Puerta Casa 7", 403),       # otro terreno
            ("benja", "Peatonal Norte", 403),    # arrendatario en Los Robles: no invita
            ("benja", "Portón Principal", 201),  # pero es propietario administrador en El Bosque
            ("sofi", "Hall Torre A", 403),       # trabajadora
            ("ema", "Puerta Casa 7", 403),       # residente
            ("lucas", "Peatonal Norte", 403),    # arriendo vencido
            ("admin", "Peatonal Norte", 403),    # personal sin persona vinculada: no es solicitante
        ]
        for quien, punto, codigo in casos:
            with self.subTest(quien=quien, punto=punto):
                self.entrar(quien)
                r = self.client.post(URL, {"nombre_invitado": "Amigo Prueba", "acceso": self.pa[punto].pk},
                                     format="json")
                self.assertEqual(r.status_code, codigo, r.content)

    def test_validaciones_400(self):
        self.entrar("ana")
        for datos in ({}, {"nombre_invitado": "Al", "acceso": self.pa["Peatonal Norte"].pk},
                      {"nombre_invitado": "Camila Soto", "acceso": 99999}, {"nombre_invitado": "Camila Soto"}):
            with self.subTest(datos=datos):
                self.assertEqual(self.client.post(URL, datos, format="json").status_code, 400)
        PuntoAcceso.objects.filter(pk=self.pa["Peatonal Norte"].pk).update(activo=False)
        r = self.client.post(URL, {"nombre_invitado": "Camila Soto", "acceso": self.pa["Peatonal Norte"].pk},
                             format="json")
        self.assertEqual(r.status_code, 400)

    def test_sin_token_401(self):
        self.assertEqual(APIClient().post(URL, {"nombre_invitado": "Camila Soto", "acceso": 1},
                                          format="json").status_code, 401)


class VerCodigoYQrTests(Base):
    def test_solo_el_solicitante_y_el_administrador_ven_el_codigo(self):
        j = self.invitar()
        detalle = f"{URL}{j['id']}/"
        self.entrar("ana")
        self.assertEqual(self.client.get(detalle).json()["codigo_qr"], j["codigo_qr"])
        self.entrar("carlos")
        self.assertEqual(self.client.get(detalle).json()["codigo_qr"], j["codigo_qr"])
        for otro in ("vale", "benja", "sofi"):                         # conocer el id no da acceso
            with self.subTest(otro=otro):
                self.entrar(otro)
                self.assertEqual(self.client.get(detalle).status_code, 403)
                self.assertEqual(self.client.get(f"{detalle}qr/").status_code, 403)
                self.assertEqual(self.client.get(URL).json()["count"], 0)

    def test_la_imagen_qr_contiene_el_codigo(self):
        j = self.invitar()
        r = self.client.get(f"{URL}{j['id']}/qr/")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/png"))
        self.assertTrue(r.content.startswith(b"\x89PNG"))
        self.assertEqual(r.content, imagen_qr(j["codigo_qr"]))         # el mismo PNG que codifica codigo_qr
        self.assertEqual(APIClient().get(f"{URL}{j['id']}/qr/").status_code, 401)
        r = self.client.get(f"{URL}{j['id']}/qr/", HTTP_ACCEPT="image/png")      # pedida como imagen
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/png"))
        self.entrar("vale")
        r = self.client.get(f"{URL}{j['id']}/qr/", HTTP_ACCEPT="image/png")      # el error sigue en JSON
        self.assertEqual((r.status_code, r["Content-Type"]), (403, "application/json"))
        self.assertIn("detail", r.json())

    def test_listado_filtrado_por_estado(self):
        a = self.invitar(nombre="Camila Soto")
        self.invitar(nombre="Pablo Díaz")
        self.canjear(a["codigo_qr"])
        self.entrar("ana")
        self.assertEqual(self.client.get(URL, {"estado": "utilizada"}).json()["count"], 1)
        self.assertEqual(self.client.get(URL, {"estado": "vigente"}).json()["count"], 1)
        self.assertEqual(self.client.get(URL, {"estado": "otra"}).status_code, 400)
        estados = {x["nombre_invitado"]: x["estado"] for x in self.client.get(URL).json()["results"]}
        self.assertEqual(estados, {"Camila Soto": "utilizada", "Pablo Díaz": "vigente"})


class CanjeTests(Base):
    """Las dos pruebas obligatorias del QR más vencida, revocada, puerta distinta y código desconocido."""

    def test_invitacion_vigente_y_sin_usar_permitida(self):
        j = self.invitar()
        r = self.canjear(j["codigo_qr"])
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json(), {
            "intento_id": r.json()["intento_id"], "resultado": "permitido", "motivo": "Invitación vigente",
            "persona": {"nombre": "Camila Soto", "tipo": "invitado"},
            "invitado_por": {"nombre": "Ana Rojas Pinto", "como": "propietario administrador de LR-A-101"},
            "acceso": {"id": self.pa["Peatonal Norte"].pk, "nombre": "Peatonal Norte"},
            "invitacion": r.json()["invitacion"], "invitacion_estado": "utilizada"})
        datos = r.json()["invitacion"]
        self.assertEqual((datos["id"], datos["vence_en"], datos["duracion_minutos"], datos["ultimo_ajuste"]),
                         (j["id"], j["vence_en"], 30, None))
        self.assertTrue(datos["emitida_en"] and datos["usada_en"])
        intento = RegistroAcceso.objects.get(pk=r.json()["intento_id"])
        self.assertEqual((intento.medio, intento.resultado, intento.persona, intento.invitacion_id),
                         ("qr", "permitido", None, j["id"]))
        self.assertEqual(intento.invitacion.solicitante, self.p["ana"])   # invitado, invitación y solicitante
        self.assertEqual(Invitacion.objects.get(pk=j["id"]).estado, "utilizada")

    def test_al_canjear_se_ve_quien_invito_al_administrador_y_el_ultimo_ajuste(self):
        j = self.invitar("carlos", "Portón Sur", "Manolito Pérez")
        r = self.client.patch(f"{URL}{j['id']}/duracion/", {"duracion_minutos": 60}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.canjear(j["codigo_qr"], "Portón Sur").json()
        self.assertEqual((r["resultado"], r["persona"]["nombre"]), ("permitido", "Manolito Pérez"))
        carlos = str(self.p["carlos"])
        self.assertEqual(r["invitado_por"], {"nombre": carlos, "como": "administrador del terreno Condominio Los Robles"})
        ajuste = r["invitacion"]["ultimo_ajuste"]
        self.assertEqual((ajuste["por"], ajuste["anterior_minutos"], ajuste["nuevo_minutos"]), (carlos, 30, 60))
        self.assertEqual(r["invitacion"]["duracion_minutos"], 60)

    def test_un_rechazo_no_muestra_quien_invito(self):
        j = self.invitar()
        for codigo, punto in ((j["codigo_qr"], "Portón Sur"), ("f" * 64, "Peatonal Norte")):   # otra puerta, desconocido
            with self.subTest(punto=punto):
                r = self.canjear(codigo, punto).json()
                self.assertEqual(r["resultado"], "denegado")
                for campo in ("persona", "invitado_por", "invitacion"):
                    self.assertNotIn(campo, r)

    def test_segundo_canje_del_mismo_codigo_denegado(self):
        j = self.invitar()
        self.assertEqual(self.canjear(j["codigo_qr"]).json()["resultado"], "permitido")
        r = self.canjear(j["codigo_qr"])
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Invitación ya utilizada"))
        self.assertNotIn("persona", r.json())                          # rechazo: sin datos personales
        self.assertEqual(RegistroAcceso.objects.filter(invitacion_id=j["id"]).count(), 2)

    def test_el_codigo_completo_no_queda_en_el_historial(self):
        j = self.invitar()
        self.canjear(j["codigo_qr"])
        self.canjear(j["codigo_qr"] + "00")                            # desconocido
        for intento in RegistroAcceso.objects.filter(medio="qr"):
            for campo in ("uid_recibido", "motivo"):
                self.assertNotIn(j["codigo_qr"], str(getattr(intento, campo) or ""))

    def test_codigo_desconocido_denegado_sin_persona(self):
        r = self.canjear("f" * 64)
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Código desconocido"))
        intento = RegistroAcceso.objects.get(pk=r.json()["intento_id"])
        self.assertEqual((intento.persona, intento.invitacion, intento.medio), (None, None, "qr"))

    def test_puerta_distinta_no_consume(self):
        j = self.invitar()
        r = self.canjear(j["codigo_qr"], "Reja Vehicular")
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "La invitación no es para este acceso"))
        self.assertEqual(Invitacion.objects.get(pk=j["id"]).estado, "vigente")
        self.assertEqual(self.canjear(j["codigo_qr"]).json()["resultado"], "permitido")

    def test_vencida_denegada(self):
        j = self.invitar()
        ahora = timezone.now()
        Invitacion.objects.filter(pk=j["id"]).update(emitida_en=ahora - timedelta(minutes=40),
                                                     vence_en=ahora - timedelta(minutes=10))
        r = self.canjear(j["codigo_qr"])
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Invitación vencida"))
        self.assertEqual(Invitacion.objects.get(pk=j["id"]).estado, "vigente")   # no se reactiva ni se consume
        self.entrar("ana")
        self.assertEqual(self.client.get(f"{URL}{j['id']}/").json()["estado"], "vencida")

    def test_solicitante_que_perdio_el_acceso(self):
        j = self.invitar()
        self.p["ana"].autorizaciones.update(activa=False)
        r = self.canjear(j["codigo_qr"])
        self.assertEqual(r.json()["motivo"], "El solicitante ya no autoriza este acceso")

    def test_publico_errores_y_codigo_en_mayusculas(self):
        j = self.invitar()
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer token-inventado")      # no se revisa: es público
        antes = RegistroAcceso.objects.count()
        self.assertEqual(c.post(CANJE, {}, format="json").status_code, 400)
        self.assertEqual(c.post(CANJE, {"codigo_qr": j["codigo_qr"]}, format="json").status_code, 400)
        self.assertEqual(c.post(CANJE, {"codigo_qr": j["codigo_qr"], "acceso": 99999}, format="json").status_code, 404)
        self.assertEqual(RegistroAcceso.objects.count(), antes)         # errores: no son intentos
        r = c.post(CANJE, {"codigo_qr": j["codigo_qr"].upper(), "acceso": self.pa["Peatonal Norte"].pk}, format="json")
        self.assertEqual((r.status_code, r.json()["resultado"]), (201, "permitido"))

    def test_limite_de_intentos_429(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"canje_invitacion": "3/min"}):
            codigos = [self.canjear("a" * 64).status_code for _ in range(4)]
        self.assertEqual(codigos, [201, 201, 201, 429])

    def canjes_desde(self, ips_reenviadas):
        """Un canje por cada X-Forwarded-For (todos llegan desde la misma conexión, como detrás de nginx)."""
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"canje_invitacion": "2/min"}):
            return [self.client.post(CANJE, {"codigo_qr": "a" * 64, "acceso": self.pa["Peatonal Norte"].pk},
                                     format="json", HTTP_X_FORWARDED_FOR=x).status_code for x in ips_reenviadas]

    def test_detras_de_nginx_el_limite_es_por_ip_real(self):
        from rest_framework.throttling import api_settings
        self.client.credentials()
        with mock.patch.object(api_settings, "NUM_PROXIES", 1):          # AWS: nginx agrega la IP real al final
            # dos clientes distintos: cada uno tiene su propio límite
            self.assertEqual(self.canjes_desde(["1.1.1.1", "2.2.2.2", "1.1.1.1", "2.2.2.2"]), [201] * 4)
            # el cliente inventa la primera IP en cada intento: se usa la que agregó nginx (la última)
            self.assertEqual(self.canjes_desde(["9.9.9.1, 3.3.3.3", "9.9.9.2, 3.3.3.3", "9.9.9.3, 3.3.3.3"]),
                             [201, 201, 429])

    def test_sin_proxy_se_ignora_x_forwarded_for(self):
        from rest_framework.throttling import api_settings
        self.client.credentials()
        with mock.patch.object(api_settings, "NUM_PROXIES", 0):          # local: no hay nginx
            self.assertEqual(self.canjes_desde(["1.1.1.1", "2.2.2.2", "3.3.3.3"]), [201, 201, 429])

    def test_dos_canjes_que_leen_vigente_a_la_vez_solo_uno_gana(self):
        """Simula la carrera: las dos peticiones ven la invitación vigente; el UPDATE condicional deja pasar una."""
        j = self.invitar()
        with mock.patch("accesos.invitaciones.motivo_de_rechazo", return_value=None):
            r1, r2 = self.canjear(j["codigo_qr"]), self.canjear(j["codigo_qr"])
        self.assertEqual([r1.json()["resultado"], r2.json()["resultado"]], ["permitido", "denegado"])
        self.assertEqual(r2.json()["motivo"], "Invitación ya utilizada")

    def test_el_solicitante_ve_el_canje_en_su_historial(self):
        j = self.invitar()
        intento_id = self.canjear(j["codigo_qr"]).json()["intento_id"]
        self.entrar("ana")
        r = self.client.get(f"/api/intentos-acceso/{intento_id}/").json()
        self.assertEqual((r["medio"], r["invitado"], r["solicitante"], r["persona"]),
                         ("qr", "Camila Soto", "Ana Rojas Pinto", None))
        self.entrar("vale")
        self.assertEqual(self.client.get(f"/api/intentos-acceso/{intento_id}/").status_code, 403)


class RevocarTests(Base):
    def test_el_solicitante_revoca_y_el_canje_se_rechaza(self):
        j = self.invitar()
        r = self.client.post(f"{URL}{j['id']}/revocar/")
        self.assertEqual((r.status_code, r.json()["estado"]), (200, "revocada"))
        r = self.canjear(j["codigo_qr"])
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Invitación revocada"))
        self.assertEqual(self.client.post(f"{URL}{j['id']}/revocar/").status_code, 400)   # no se revoca dos veces

    def test_quien_puede_revocar(self):
        j = self.invitar()
        self.entrar("vale")
        self.assertEqual(self.client.post(f"{URL}{j['id']}/revocar/").status_code, 403)
        self.entrar("carlos")                                          # administrador del terreno
        self.assertEqual(self.client.post(f"{URL}{j['id']}/revocar/").status_code, 200)

    def test_no_se_revoca_una_utilizada(self):
        j = self.invitar()
        self.canjear(j["codigo_qr"])
        self.entrar("ana")
        self.assertEqual(self.client.post(f"{URL}{j['id']}/revocar/").status_code, 400)


class DuracionTests(Base):
    def test_administrador_cambia_el_predeterminado_y_afecta_solo_a_las_nuevas(self):
        vieja = self.invitar()
        self.entrar("carlos")
        r = self.client.post(f"/api/terrenos/{self.robles.pk}/duracion-invitaciones/", {"duracion_minutos": 45},
                             format="json")
        self.assertEqual((r.status_code, r.json()["duracion_invitacion_minutos"]), (200, 45))
        nueva = self.invitar()
        self.assertEqual((vieja["duracion_minutos"], nueva["duracion_minutos"]), (30, 45))
        self.assertEqual(Invitacion.objects.get(pk=vieja["id"]).duracion_minutos, 30)     # la existente no cambia
        ajuste = AjusteDuracion.objects.get(invitacion__isnull=True)
        self.assertEqual((ajuste.cambiado_por.username, ajuste.terreno, ajuste.anterior_minutos, ajuste.nuevo_minutos),
                         ("carlos", self.robles, 30, 45))

    def test_solo_el_administrador_cambia_el_predeterminado(self):
        for quien in ("ana", "benja"):
            with self.subTest(quien=quien):
                self.entrar(quien)
                r = self.client.post(f"/api/terrenos/{self.robles.pk}/duracion-invitaciones/",
                                     {"duracion_minutos": 45}, format="json")
                self.assertEqual(r.status_code, 403)
        self.entrar("carlos")                                          # por PATCH del terreno no se cambia
        self.client.patch(f"/api/terrenos/{self.robles.pk}/", {"duracion_invitacion_minutos": 999}, format="json")
        self.assertEqual(Terreno.objects.get(pk=self.robles.pk).duracion_invitacion_minutos, 30)
        self.assertFalse(AjusteDuracion.objects.exists())

    def test_ajustar_una_vigente_mantiene_la_emision_y_el_qr_usa_el_nuevo_vencimiento(self):
        j = self.invitar()
        inv = Invitacion.objects.get(pk=j["id"])
        self.entrar("carlos")
        r = self.client.patch(f"{URL}{j['id']}/duracion/", {"duracion_minutos": 90}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        inv.refresh_from_db()
        self.assertEqual((inv.duracion_minutos, inv.vence_en - inv.emitida_en), (90, timedelta(minutes=90)))
        ajuste = AjusteDuracion.objects.get(invitacion=inv)
        self.assertEqual((ajuste.cambiado_por.username, ajuste.anterior_minutos, ajuste.nuevo_minutos), ("carlos", 30, 90))
        # Acortar: emitida hace 10 minutos y ahora dura 5 → el MISMO código (el QR original) ya está vencido
        ahora = timezone.now()
        Invitacion.objects.filter(pk=inv.pk).update(emitida_en=ahora - timedelta(minutes=10),
                                                    vence_en=ahora + timedelta(minutes=80))
        self.assertEqual(self.client.patch(f"{URL}{j['id']}/duracion/", {"duracion_minutos": 5},
                                           format="json").status_code, 200)
        r = self.canjear(j["codigo_qr"])
        self.assertEqual((r.json()["resultado"], r.json()["motivo"]), ("denegado", "Invitación vencida"))

    def test_rechaza_ajuste_sin_permiso_duracion_invalida_y_consumida(self):
        j = self.invitar()
        self.entrar("ana")                                             # el solicitante no ajusta la duración
        self.assertEqual(self.client.patch(f"{URL}{j['id']}/duracion/", {"duracion_minutos": 60},
                                           format="json").status_code, 403)
        self.entrar("carlos")
        for valor in (0, -5, 1441, "abc", None):
            with self.subTest(valor=valor):
                r = self.client.patch(f"{URL}{j['id']}/duracion/", {"duracion_minutos": valor}, format="json")
                self.assertEqual(r.status_code, 400)
        self.canjear(j["codigo_qr"])
        r = self.client.patch(f"{URL}{j['id']}/duracion/", {"duracion_minutos": 60}, format="json")
        self.assertEqual(r.status_code, 400)                           # utilizada: no se reactiva
        self.assertEqual(Invitacion.objects.get(pk=j["id"]).estado, "utilizada")
        self.assertEqual(AjusteDuracion.objects.count(), 0)

    def test_auditoria_visible_para_el_administrador(self):
        j = self.invitar()
        self.entrar("carlos")
        self.client.patch(f"{URL}{j['id']}/duracion/", {"duracion_minutos": 60}, format="json")
        r = self.client.get("/api/ajustes-duracion/").json()
        self.assertEqual(r["count"], 1)
        self.assertEqual((r["results"][0]["cambiado_por"], r["results"][0]["anterior_minutos"],
                          r["results"][0]["nuevo_minutos"], r["results"][0]["tipo"]), ("carlos", 30, 60, "invitacion"))
        self.entrar("ana")
        self.assertEqual(self.client.get("/api/ajustes-duracion/").json()["count"], 0)


@unittest.skipUnless(connection.vendor == "mysql", "Prueba con hilos reales: solo en MariaDB")
class CanjeSimultaneoMariaDBTests(TransactionTestCase):
    """Dos canjes del mismo código al mismo tiempo, en hilos separados (cada uno con su conexión)."""

    def test_un_solo_exito(self):
        call_command("cargar_datos", stdout=io.StringIO())
        cache.clear()
        ana = Persona.objects.get(email="ana@smartconnect.test")
        punto = PuntoAcceso.objects.get(nombre="Peatonal Norte")
        inv = Invitacion(solicitante=ana, nombre_invitado="Camila Soto", punto_acceso=punto, codigo="c" * 64,
                         emitida_en=timezone.now(), duracion_minutos=30)
        inv.calcular_vencimiento()
        inv.save()
        resultados, barrera = [], threading.Barrier(5)

        def canjear():
            barrera.wait()
            r = APIClient().post(CANJE, {"codigo_qr": "c" * 64, "acceso": punto.pk}, format="json")
            resultados.append(r.json()["resultado"])
            connection.close()

        hilos = [threading.Thread(target=canjear) for _ in range(5)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertEqual(sorted(resultados), ["denegado"] * 4 + ["permitido"])
        self.assertEqual(RegistroAcceso.objects.filter(invitacion=inv, resultado="permitido").count(), 1)
