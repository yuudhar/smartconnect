"""Lectura de la configuración desde variables de entorno (y un archivo .env opcional).

Los secretos (SECRET_KEY, clave de la base) no van en el repositorio: se escriben en `.env` en local
o en el archivo de entorno del servicio en AWS. `.env.example` muestra qué variables existen.
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


def cargar_env(ruta: Path) -> None:
    """Carga CLAVE=valor desde `ruta` si existe. Una variable ya definida en el sistema tiene prioridad."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


def texto(clave: str, defecto: str | None = None) -> str:
    valor = os.environ.get(clave, defecto)
    if valor is None:
        raise ImproperlyConfigured(f"Falta la variable de entorno {clave}. Revisa tu archivo .env (ver .env.example).")
    return valor


def booleano(clave: str, defecto: bool = False) -> bool:
    return os.environ.get(clave, str(defecto)).strip().lower() in ("1", "true", "si", "sí", "yes")


def lista(clave: str, defecto: str = "") -> list[str]:
    return [x.strip() for x in os.environ.get(clave, defecto).split(",") if x.strip()]
