"""Semillas: ~100 registros por tabla maestra, con relaciones válidas y cuentas para los escenarios de prueba.

    python manage.py cargar_datos --reset    # datos base (ana, carlos, ema...)
    python manage.py semillas                # agrega los datos demo; se puede repetir sin duplicar

Cada registro demo tiene un identificador estable (id fijo, código, RUT, usuario, UID o código de invitación),
así que una segunda ejecución encuentra lo que ya existe y no crea nada nuevo. Los id demo parten en 1001 para
no chocar con los datos base.

Cierre: también crea credenciales RFID (una por residente demo + las de los escenarios, una bloqueada), dos
lectores UID en TR-D001, el operador de TR-D001, una cuenta de propietario administrador para invitar,
invitaciones QR ya usadas, revocadas y vencidas (ninguna vigente: los códigos de este archivo no sirven para
entrar) e intentos por UID y QR.
"""
import hashlib
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accesos.management.commands.cargar_datos import CLAVE_PRUEBA, TEXTO_CLAVE, clave_lector, rut_con_dv
from accesos.models import (AjusteDuracion, Autorizacion, AutorizacionPunto, Dispositivo, Invitacion, PuntoAcceso,
                            RegistroAcceso, Rol)
from personas.models import Credencial, Persona
from viviendas.models import Edificio, Terreno, Vivienda

TERRENOS = 100            # uno por número: TR-D001 ... TR-D100
ADMINISTRADORES = 10      # cada uno administra 10 terrenos seguidos
INTENTOS = 120            # historial de noviembre 2026 en los terrenos de admin.demo01

NOMBRES = ["Camila", "Diego", "Valentina", "Matías", "Fernanda", "Joaquín", "Isidora", "Tomás", "Antonia", "Benjamín"]
APELLIDOS = ["González", "Muñoz", "Rojas", "Díaz", "Pérez", "Soto", "Contreras", "Silva", "Martínez", "Sepúlveda"]

ROLES = [
    ("propietario_admin", "Dueño que administra las personas de su vivienda", "vivienda", True),
    ("propietario", "Copropietario de la vivienda", "vivienda", False),
    ("arrendatario", "Arrienda la vivienda", "vivienda", False),
    ("residente", "Convive en la vivienda sin ser dueño ni arrendatario", "vivienda", False),
    ("trabajador", "Trabaja en el terreno (conserje, guardia, jardinero)", "terreno", False),
    ("invitado", "Llave entregada por el propietario administrador (visita, nana, familiar)", "vivienda", False),
    ("operador", "Opera la caseta: consulta los maestros del terreno, no modifica", "terreno", False),
]

# Lectores UID de TR-D001: (nombre, id del punto, clave lógica → clave "lector-<...>-local")
LECTORES_DEMO = [("Lector Principal D001", 1001, "principal_d001"), ("Lector Servicio D001", 1101, "servicio_d001")]


def codigo_demo(nombre):
    """Código de invitación fijo (64 hex) para que repetir las semillas no duplique. Ninguna queda vigente."""
    return hashlib.sha256(f"smartconnect-semilla-{nombre}".encode()).hexdigest()


class Command(BaseCommand):
    help = "Agrega ~100 registros demo por tabla maestra y cuentas de prueba. Repetirlo no duplica nada."

    def handle(self, *args, **opts):
        self.creados = {}
        with transaction.atomic():
            self.cargar()
        total = sum(self.creados.values())
        for tabla, n in self.creados.items():
            self.stdout.write(f"  {tabla:<20} {n} nuevos")
        conteo = {"personas": Persona.objects.count(), "terrenos": Terreno.objects.count(),
                  "viviendas": Vivienda.objects.count(), "puntos de acceso": PuntoAcceso.objects.count(),
                  "intentos (historial)": RegistroAcceso.objects.count()}
        self.stdout.write("En la base: " + ", ".join(f"{k} {v}" for k, v in conteo.items()))
        if total:
            self.stdout.write(self.style.SUCCESS(f"Semillas cargadas: {total} registros nuevos."))
        else:
            self.stdout.write(self.style.SUCCESS("Las semillas ya estaban cargadas: no se duplicó nada."))
        self.stdout.write(f"Cuentas demo: admin.demo01 … admin.demo10, residente.demo, trabajador.demo, "
                          f"sinpermiso.demo, propietario.demo, operador.demo. Contraseña: {TEXTO_CLAVE}")
        self.stdout.write("Lectores UID demo: " + ", ".join(f"{n} → {clave_lector(k)}" for n, _, k in LECTORES_DEMO))

    # ------------------------------------------------------------------ ayudantes

    def obtener(self, modelo, defaults=None, **clave):
        """get_or_create que valida con full_clean() al crear y cuenta lo nuevo."""
        obj = modelo.objects.filter(**clave).first()
        if obj:
            return obj
        obj = modelo(**clave, **(defaults or {}))
        obj.full_clean()
        obj.save()
        nombre = modelo._meta.verbose_name_plural
        self.creados[nombre] = self.creados.get(nombre, 0) + 1
        return obj

    def cuenta(self, persona, username):
        """Cuenta de login activa con la clave de prueba, vinculada a la persona."""
        if persona.usuario_id:
            return persona.usuario
        User = get_user_model()
        user = User.objects.filter(username=username).first()
        if user is None:
            user = User(username=username, email=persona.email, first_name=persona.nombres,
                        last_name=persona.apellidos, password=self.clave_hash, is_active=True)
            user.save()
            self.creados["cuentas de login"] = self.creados.get("cuentas de login", 0) + 1
        persona.usuario = user
        persona.save(update_fields=["usuario"])
        return user

    def persona(self, pk, numero_rut, nombres, apellidos, email):
        return self.obtener(Persona, pk=pk, defaults={
            "rut": rut_con_dv(numero_rut), "nombres": nombres, "apellidos": apellidos, "email": email,
            "documento_verificado": True})

    def autorizar(self, persona, rol, terreno, puntos, vivienda=None, otorgada_por=None):
        aut = self.obtener(Autorizacion, persona=persona, rol=rol, terreno=terreno, vivienda=vivienda,
                           defaults={"otorgada_por": otorgada_por, "fecha_inicio": datetime(2026, 1, 1).date()})
        for punto in puntos:
            self.obtener(AutorizacionPunto, autorizacion=aut, punto_acceso=punto)
        return aut

    # ------------------------------------------------------------------ carga

    def cargar(self):
        self.clave_hash = make_password(CLAVE_PRUEBA)
        rol = {nombre: self.obtener(Rol, nombre=nombre, defaults={"descripcion": d, "ambito": a, "puede_otorgar": o})
               for nombre, d, a, o in ROLES}

        # Administradores demo: personas 1101-1110, con cuenta admin.demo01 ... admin.demo10
        admins = []
        for n in range(1, ADMINISTRADORES + 1):
            p = self.persona(1100 + n, 24_000_000 + n, NOMBRES[n - 1], f"{APELLIDOS[n - 1]} Administración Demo",
                             f"admin.demo{n:02d}@smartconnect.test")
            self.cuenta(p, f"admin.demo{n:02d}")
            admins.append(p)

        # Terrenos, edificios, viviendas, puntos y residentes: id 1001-1100 (uno por terreno)
        self.principal, self.residentes, self.aut_residente = {}, {}, {}
        for n in range(1, TERRENOS + 1):
            pk = 1000 + n
            terreno = self.obtener(Terreno, pk=pk, defaults={
                "codigo": f"TR-D{n:03d}", "nombre": f"Condominio Demo {n:03d}",
                "direccion": f"Pasaje Demo {n:03d}, Santiago", "administrador": admins[(n - 1) // 10]})
            if n % 2:   # impares: un departamento en la Torre 1
                edificio = self.obtener(Edificio, pk=pk, defaults={"terreno": terreno, "nombre": "Torre 1", "pisos": 5})
                vivienda = self.obtener(Vivienda, pk=pk, defaults={
                    "codigo": f"D{n:03d}-T1-101", "tipo": "departamento", "numero": "101",
                    "terreno": terreno, "edificio": edificio})
            else:       # pares: una casa
                vivienda = self.obtener(Vivienda, pk=pk, defaults={
                    "codigo": f"D{n:03d}-C-01", "tipo": "casa", "numero": "1", "terreno": terreno})
            principal = self.obtener(PuntoAcceso, pk=pk, defaults={
                "nombre": f"Acceso Principal D{n:03d}", "tipo": "peatonal", "terreno": terreno})
            residente = self.persona(pk, 23_000_000 + n, NOMBRES[n % 10], f"{APELLIDOS[(n // 10) % 10]} Demo",
                                     f"residente.d{n:03d}@smartconnect.test")
            self.aut_residente[n] = self.autorizar(residente, rol["propietario_admin"], terreno, [principal], vivienda)
            self.principal[n], self.residentes[n] = principal, residente

        # Escenarios de prueba en TR-D001 (personas 1111-1113)
        t1, v1 = Terreno.objects.get(pk=1001), Vivienda.objects.get(pk=1001)
        servicio = self.obtener(PuntoAcceso, pk=1101, defaults={
            "nombre": "Portón de Servicio D001", "tipo": "vehicular", "terreno": t1})
        residente = self.persona(1111, 25_000_001, "Renata", "Residente Demo", "residente.demo@smartconnect.test")
        trabajador = self.persona(1112, 25_000_002, "Tomás", "Trabajador Demo", "trabajador.demo@smartconnect.test")
        sin_permiso = self.persona(1113, 25_000_003, "Sergio", "Sin Permiso Demo", "sinpermiso.demo@smartconnect.test")
        for p, usuario in ((residente, "residente.demo"), (trabajador, "trabajador.demo"), (sin_permiso, "sinpermiso.demo")):
            self.cuenta(p, usuario)
        # residente: solo el acceso principal · trabajador: principal y servicio, sin vivienda · sin_permiso: nada
        aut_res = self.autorizar(residente, rol["residente"], t1, [self.principal[1]], v1, otorgada_por=self.residentes[1])
        aut_trab = self.autorizar(trabajador, rol["trabajador"], t1, [self.principal[1], servicio], otorgada_por=admins[0])

        # Historial: 120 intentos en noviembre 2026, en los 10 terrenos de admin.demo01 (fechas fijas → no se duplican)
        inicio = timezone.make_aware(datetime(2026, 11, 1, 7, 0), timezone.get_current_timezone())
        for k in range(INTENTOS):
            n = 1 + k % 10
            fecha = inicio + timedelta(hours=6 * k)
            if k % 6 == 5:
                persona, punto, aut, resultado, motivo = (sin_permiso, self.principal[n], None, "denegado",
                                                          "Sin autorización en este terreno")
            elif k % 6 == 4 and n == 1:
                persona, punto, aut, resultado, motivo = (residente, servicio, None, "denegado",
                                                          "Punto de acceso no autorizado")
            elif k % 6 == 2 and n == 1:
                persona, punto, aut, resultado, motivo = (trabajador, servicio, aut_trab, "permitido",
                                                          "Autorización vigente: trabajador")
            elif k % 6 == 0 and n == 1:
                persona, punto, aut, resultado, motivo = (residente, self.principal[1], aut_res, "permitido",
                                                          "Autorización vigente: residente")
            else:
                persona, punto, aut, resultado, motivo = (self.residentes[n], self.principal[n], self.aut_residente[n],
                                                          "permitido", "Autorización vigente: propietario_admin")
            self.obtener(RegistroAcceso, fecha_hora=fecha, punto_acceso=punto, persona=persona, defaults={
                "medio": "movil", "sentido": "entrada" if k % 2 == 0 else "salida",
                "resultado": resultado, "motivo": motivo, "autorizacion": aut})

        self.cargar_cierre(rol, admins, residente, trabajador, sin_permiso, servicio, aut_res, aut_trab)

    # ------------------------------------------------------------------ cierre: UID, QR y operador

    def cargar_cierre(self, rol, admins, residente, trabajador, sin_permiso, servicio, aut_res, aut_trab):
        t1, principal = Terreno.objects.get(pk=1001), self.principal[1]
        tz = timezone.get_current_timezone()

        def momento(dia, hora, minuto=0):
            return timezone.make_aware(datetime(2026, 11, dia, hora, minuto), tz)

        # Credenciales RFID: una por residente demo (05A0000001...) y las de los escenarios
        for n, persona in self.residentes.items():
            self.obtener(Credencial, uid=f"05A{n:07d}", defaults={"persona": persona, "tipo": "tarjeta"})
        cred = {}
        for clave, uid, persona, estado in [("residente", "05D0000001", residente, "activa"),
                                            ("trabajador", "05D0000002", trabajador, "activa"),
                                            ("sinpermiso", "05D0000003", sin_permiso, "activa"),
                                            ("bloqueada", "05D0000004", residente, "bloqueada")]:
            cred[clave] = self.obtener(Credencial, uid=uid, defaults={"persona": persona, "tipo": "llavero",
                                                                      "estado": estado})

        # Lectores UID de TR-D001 (clave: lector-principal-d001-local y lector-servicio-d001-local)
        for nombre, punto_id, clave in LECTORES_DEMO:
            if not Dispositivo.objects.filter(nombre=nombre, punto_acceso_id=punto_id).exists():
                lector = Dispositivo(nombre=nombre, punto_acceso_id=punto_id)
                lector.asignar_clave(clave_lector(clave))
                self.obtener(Dispositivo, nombre=nombre, punto_acceso_id=punto_id,
                             defaults={"clave_hash": lector.clave_hash})

        # Operador de TR-D001: consulta los maestros del terreno, no modifica nada
        operador = self.persona(1114, 25_000_004, "Olivia", "Operadora Demo", "operador.demo@smartconnect.test")
        self.cuenta(operador, "operador.demo")
        self.autorizar(operador, rol["operador"], t1, [], otorgada_por=admins[0])

        # Propietario administrador que invita: el residente demo de D001 (ya es propietario_admin de su vivienda)
        propietario = self.residentes[1]
        self.cuenta(propietario, "propietario.demo")

        # Invitaciones QR de ejemplo: utilizada, revocada y vencida (ninguna vigente)
        inv = {}
        for clave, dia, nombre, estado in [("utilizada", 20, "Camila Invitada Demo", "utilizada"),
                                           ("revocada", 21, "Pablo Invitado Demo", "revocada"),
                                           ("vencida", 22, "Rocío Invitada Demo", "vigente")]:
            emitida = momento(dia, 18)
            inv[clave] = self.obtener(Invitacion, codigo=codigo_demo(clave), defaults={
                "solicitante": propietario, "nombre_invitado": nombre, "punto_acceso": principal,
                "emitida_en": emitida, "duracion_minutos": 30, "vence_en": emitida + timedelta(minutes=30),
                "estado": estado,
                "usada_en": emitida + timedelta(minutes=10) if estado == "utilizada" else None,
                "revocada_en": emitida + timedelta(minutes=5) if estado == "revocada" else None})

        # Duración predeterminada de TR-D002 cambiada a 45 por admin.demo01, con su auditoría
        t2 = Terreno.objects.get(pk=1002)
        if t2.duracion_invitacion_minutos == 30 and not AjusteDuracion.objects.filter(terreno=t2).exists():
            t2.duracion_invitacion_minutos = 45
            t2.save(update_fields=["duracion_invitacion_minutos"])
        self.obtener(AjusteDuracion, terreno=t2, invitacion=None, nuevo_minutos=45, defaults={
            "cambiado_por": admins[0].usuario, "anterior_minutos": 30, "fecha_hora": momento(19, 9)})

        # Intentos por UID y QR en TR-D001 (fechas fijas: no se duplican)
        intentos = [
            # (momento, punto, medio, resultado, motivo, persona, credencial, autorización, invitación)
            (momento(23, 8, 1), principal, "uid", "permitido", "Autorización vigente: residente", residente,
             cred["residente"], aut_res, None),
            (momento(23, 8, 31), servicio, "uid", "permitido", "Autorización vigente: trabajador", trabajador,
             cred["trabajador"], aut_trab, None),
            (momento(23, 9, 1), principal, "uid", "denegado", "Credencial bloqueada", residente,
             cred["bloqueada"], None, None),
            (momento(23, 9, 31), principal, "uid", "denegado", "Sin autorización en este terreno", sin_permiso,
             cred["sinpermiso"], None, None),
            (momento(23, 10, 1), principal, "uid", "denegado", "Credencial desconocida", None, None, None, None),
            (momento(20, 18, 10), principal, "qr", "permitido", "Invitación vigente", None, None, None, inv["utilizada"]),
            (momento(20, 18, 11), principal, "qr", "denegado", "Invitación ya utilizada", None, None, None,
             inv["utilizada"]),
            (momento(21, 18, 20), principal, "qr", "denegado", "Invitación revocada", None, None, None, inv["revocada"]),
            (momento(22, 19, 0), principal, "qr", "denegado", "Invitación vencida", None, None, None, inv["vencida"]),
        ]
        for fecha, punto, medio, resultado, motivo, persona, credencial, aut, invitacion in intentos:
            self.obtener(RegistroAcceso, fecha_hora=fecha, punto_acceso=punto, medio=medio, defaults={
                "persona": persona, "credencial": credencial, "autorizacion": aut, "invitacion": invitacion,
                "uid_recibido": credencial.uid if credencial else ("05DFFFFFFF" if medio == "uid" else None),
                "resultado": resultado, "motivo": motivo})
