"""Semillas: ~100 registros por tabla maestra, con relaciones válidas y cuentas para los escenarios de prueba.

    python manage.py cargar_datos --reset    # datos base (ana, carlos, ema...)
    python manage.py semillas                # agrega los datos demo; se puede repetir sin duplicar

Cada registro demo tiene un identificador estable (id fijo, código, RUT o usuario), así que una segunda
ejecución encuentra lo que ya existe y no crea nada nuevo. Los id demo parten en 1001 para no chocar con
los datos base.
"""
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accesos.management.commands.cargar_datos import CLAVE_PRUEBA, rut_con_dv
from accesos.models import Autorizacion, AutorizacionPunto, PuntoAcceso, RegistroAcceso, Rol
from personas.models import Persona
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
]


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
                          f"sinpermiso.demo. Contraseña: {CLAVE_PRUEBA}")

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
