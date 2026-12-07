from django.contrib import admin

from .models import (AperturaDispositivo, Autorizacion, AutorizacionPunto, Dispositivo, PuntoAcceso, RegistroAcceso,
                     Rol)

admin.site.register([Rol, PuntoAcceso, Autorizacion, AutorizacionPunto, RegistroAcceso, AperturaDispositivo])


@admin.register(Dispositivo)
class DispositivoAdmin(admin.ModelAdmin):
    list_display = ("id", "nombre", "punto_acceso", "activo", "creado_en")
    readonly_fields = ("clave_hash",)     # la clave se crea con: python manage.py crear_lector
