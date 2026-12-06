"""python manage.py crear_lector --acceso 1 --nombre "Lector Peatonal Norte"

Crea un lector UID para un punto de acceso y muestra su clave UNA sola vez (en la base queda solo el hash).
Con --rotar <id> genera una clave nueva para un lector existente (la anterior deja de servir).
"""
from django.core.management.base import BaseCommand, CommandError

from accesos.models import Dispositivo, PuntoAcceso


class Command(BaseCommand):
    help = "Crea un lector UID (dispositivo) y muestra su clave una sola vez."

    def add_arguments(self, parser):
        parser.add_argument("--acceso", type=int, help="id del punto de acceso donde está instalado")
        parser.add_argument("--nombre", help="nombre del lector (al menos 3 caracteres)")
        parser.add_argument("--rotar", type=int, help="id de un lector existente: le genera una clave nueva")

    def handle(self, *args, **o):
        if o["rotar"]:
            lector = Dispositivo.objects.filter(pk=o["rotar"]).first()
            if lector is None:
                raise CommandError(f"No existe el lector {o['rotar']}.")
        else:
            if not o["acceso"] or not o["nombre"]:
                raise CommandError("Indica --acceso <id> y --nombre \"...\" (o --rotar <id>).")
            punto = PuntoAcceso.objects.filter(pk=o["acceso"]).first()
            if punto is None:
                raise CommandError(f"No existe el punto de acceso {o['acceso']}.")
            lector = Dispositivo(nombre=o["nombre"], punto_acceso=punto)
        clave = lector.asignar_clave()
        lector.full_clean()
        lector.save()
        self.stdout.write(f"Lector {lector.pk}: {lector.nombre} · acceso {lector.punto_acceso_id} "
                          f"({lector.punto_acceso.nombre})")
        self.stdout.write(f"Clave (guárdala ahora, no se vuelve a mostrar): {clave}")
        self.stdout.write(f"Uso: Authorization: Lector {clave}")
