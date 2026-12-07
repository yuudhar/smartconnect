"""Genera docs/modelo_fisico.md: cada tabla con sus columnas, tipos (MariaDB), nulos, claves y restricciones.

    python docs/generar_modelo_fisico.py

Se lee directo de los modelos de Django, así que siempre coincide con las migraciones.
"""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("SECRET_KEY", "solo-para-generar-el-modelo")

import django  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from django.db import models  # noqa: E402

APPS = ("personas", "viviendas", "accesos")

TIPOS = {   # tipo interno de Django → tipo en MariaDB (lo que crean las migraciones con el backend mysql)
    "BigAutoField": "bigint AUTO_INCREMENT", "AutoField": "int AUTO_INCREMENT", "BooleanField": "bool",
    "DateTimeField": "datetime(6)", "DateField": "date", "PositiveIntegerField": "int UNSIGNED",
    "PositiveSmallIntegerField": "smallint UNSIGNED", "TextField": "longtext", "IntegerField": "int",
}


CHECKS = {   # las restricciones CHECK escritas como en SQL
    "vivienda_casa_sin_edificio_depto_con_edificio":
        "(edificio_id IS NULL AND tipo = 'casa') OR (edificio_id IS NOT NULL AND tipo = 'departamento')",
    "punto_edificio_o_vivienda_no_ambos": "edificio_id IS NULL OR vivienda_id IS NULL",
    "autorizacion_fecha_fin_posterior": "fecha_fin IS NULL OR fecha_fin >= fecha_inicio",
    "invitacion_vence_despues_de_emitir": "vence_en > emitida_en",
}


def tipo(campo):
    if isinstance(campo, models.ForeignKey):
        destino = campo.target_field
        return "int" if destino.get_internal_type() == "AutoField" else "bigint"
    interno = campo.get_internal_type()
    if interno == "CharField":
        return f"varchar({campo.max_length})"
    if interno == "EmailField":
        return f"varchar({campo.max_length})"
    if interno == "DecimalField":
        return f"decimal({campo.max_digits},{campo.decimal_places})"
    return TIPOS.get(interno, interno)


def detalle(campo):
    partes = []
    if campo.choices:
        partes.append(" \\| ".join(str(v) for v, _ in campo.choices))
    if campo.has_default() and not callable(campo.default):
        partes.append(f"por defecto {campo.default}")
    for v in campo._validators:          # solo las validaciones declaradas en el modelo
        nombre = type(v).__name__
        if nombre == "MinLengthValidator":
            partes.append(f"mín. {v.limit_value} caracteres")
        elif nombre == "MinValueValidator":
            partes.append(f"≥ {v.limit_value}")
        elif nombre == "MaxValueValidator":
            partes.append(f"≤ {v.limit_value}")
    if isinstance(campo, models.ForeignKey):
        accion = {models.PROTECT: "PROTECT", models.CASCADE: "CASCADE", models.SET_NULL: "SET NULL"}
        partes.append(f"ON DELETE {accion.get(campo.remote_field.on_delete, '?')} (Django)")
    return " · ".join(partes)


def tabla(modelo):
    m = modelo._meta
    filas = [f"### `{m.db_table}` — {modelo.__name__}", ""]
    if modelo.__doc__ and not modelo.__doc__.startswith(modelo.__name__ + "("):
        filas += [modelo.__doc__.strip().splitlines()[0], ""]
    filas += ["| Columna | Tipo | Nulo | Clave | Detalle |", "|---|---|---|---|---|"]
    for campo in m.concrete_fields:
        clave = "PK" if campo.primary_key else ""
        if isinstance(campo, models.ForeignKey):
            clave = f"FK → `{campo.related_model._meta.db_table}`"
            if campo.unique:
                clave += " · UK"
        elif campo.unique and not campo.primary_key:
            clave = "UK"
        filas.append(f"| `{campo.column}` | {tipo(campo)} | {'sí' if campo.null else 'no'} | {clave} | {detalle(campo)} |")
    extras = []
    for r in m.constraints:
        if isinstance(r, models.UniqueConstraint):
            extras.append(f"- **UNIQUE** `{r.name}` ({', '.join(r.fields)})")
        elif isinstance(r, models.CheckConstraint):
            extras.append(f"- **CHECK** `{r.name}`: `{CHECKS.get(r.name, r.condition)}`")
    indices = [c.column for c in m.concrete_fields if c.db_index and not c.unique and not c.primary_key
               and not isinstance(c, models.ForeignKey)]
    if indices:
        extras.append(f"- **Índice** en {', '.join(f'`{c}`' for c in indices)}")
    if m.ordering:
        extras.append(f"- Orden predeterminado: {', '.join(m.ordering)}")
    if extras:
        filas += ["", *extras]
    return filas + [""]


def main():
    modelos = [m for m in apps.get_models() if m._meta.app_label in APPS]
    texto = [
        "# SmartConnect · Modelo físico",
        "",
        "Generado con `python docs/generar_modelo_fisico.py` a partir de los modelos (las migraciones crean "
        "exactamente estas tablas). Tipos de **MariaDB** (motor InnoDB, `utf8mb4`). En SQLite los nombres de "
        "tipo cambian, pero las columnas, claves y restricciones son las mismas.",
        "",
        "- Todas las tablas tienen `id` autoincremental como clave primaria.",
        "- Cada `FK` crea un índice y una clave foránea. `PROTECT` lo aplica Django: no deja borrar un registro "
        "con datos relacionados (la API responde 409).",
        "- `auth_user` es la tabla de cuentas de Django (login con JWT); `personas_persona.usuario_id` la referencia.",
        "",
        f"Tablas propias: **{len(modelos)}**.",
        "",
    ]
    for app in APPS:
        texto += [f"## App `{app}`", ""]
        for modelo in (m for m in modelos if m._meta.app_label == app):
            texto += tabla(modelo)
    destino = RAIZ / "docs" / "modelo_fisico.md"
    destino.write_text("\n".join(texto), encoding="utf-8")
    print(f"Escrito {destino} ({len(modelos)} tablas)")


if __name__ == "__main__":
    main()
