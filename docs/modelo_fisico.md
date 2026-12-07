# SmartConnect · Modelo físico

Generado con `python docs/generar_modelo_fisico.py` a partir de los modelos (las migraciones crean exactamente estas tablas). Tipos de **MariaDB** (motor InnoDB, `utf8mb4`). En SQLite los nombres de tipo cambian, pero las columnas, claves y restricciones son las mismas.

- Todas las tablas tienen `id` autoincremental como clave primaria.
- Cada `FK` crea un índice y una clave foránea. `PROTECT` lo aplica Django: no deja borrar un registro con datos relacionados (la API responde 409).
- `auth_user` es la tabla de cuentas de Django (login con JWT); `personas_persona.usuario_id` la referencia.

Tablas propias: **14**.

## App `personas`

### `personas_persona` — Persona

Persona que participa en el sistema (datos ficticios).

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `rut` | varchar(12) | no | UK |  |
| `nombres` | varchar(80) | no |  | mín. 3 caracteres |
| `apellidos` | varchar(80) | no |  | mín. 3 caracteres |
| `email` | varchar(254) | no | UK |  |
| `telefono` | varchar(20) | sí |  |  |
| `activo` | bool | no |  | por defecto True |
| `documento_verificado` | bool | no |  | por defecto False |
| `creado_en` | datetime(6) | no |  |  |
| `usuario_id` | int | sí | FK → `auth_user` · UK | ON DELETE SET NULL (Django) |

- Orden predeterminado: apellidos, nombres

### `personas_credencial` — Credencial

Credencial RFID personal: un solo titular, no se comparte.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `uid` | varchar(32) | no | UK |  |
| `persona_id` | bigint | no | FK → `personas_persona` | ON DELETE PROTECT (Django) |
| `tipo` | varchar(10) | no |  | tarjeta \| llavero · por defecto tarjeta |
| `estado` | varchar(10) | no |  | activa \| bloqueada \| perdida · por defecto activa |
| `fecha_emision` | date | no |  |  |

## App `viviendas`

### `viviendas_terreno` — Terreno

Terreno cercado (conjunto residencial) con un administrador responsable.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `codigo` | varchar(20) | no | UK |  |
| `nombre` | varchar(80) | no |  | mín. 3 caracteres |
| `direccion` | varchar(150) | no |  |  |
| `administrador_id` | bigint | no | FK → `personas_persona` | ON DELETE PROTECT (Django) |
| `latitud` | decimal(9,6) | sí |  |  |
| `longitud` | decimal(9,6) | sí |  |  |
| `activo` | bool | no |  | por defecto True |
| `creado_en` | datetime(6) | no |  |  |
| `duracion_invitacion_minutos` | int UNSIGNED | no |  | por defecto 30 · ≥ 1 · ≤ 1440 |

### `viviendas_edificio` — Edificio

Edificio (torre o block) dentro de un terreno. Solo existe para departamentos.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `terreno_id` | bigint | no | FK → `viviendas_terreno` | ON DELETE PROTECT (Django) |
| `nombre` | varchar(50) | no |  | mín. 3 caracteres |
| `pisos` | smallint UNSIGNED | no |  | por defecto 1 |
| `activo` | bool | no |  | por defecto True |

- **UNIQUE** `edificio_nombre_unico_por_terreno` (terreno, nombre)

### `viviendas_vivienda` — Vivienda

Casa o departamento. Una casa va directo en el terreno; un depto dentro de un edificio.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `codigo` | varchar(20) | no | UK |  |
| `tipo` | varchar(12) | no |  | casa \| departamento |
| `numero` | varchar(20) | no |  |  |
| `terreno_id` | bigint | no | FK → `viviendas_terreno` | ON DELETE PROTECT (Django) |
| `edificio_id` | bigint | sí | FK → `viviendas_edificio` | ON DELETE PROTECT (Django) |
| `activa` | bool | no |  | por defecto True |

- **CHECK** `vivienda_casa_sin_edificio_depto_con_edificio`: `(edificio_id IS NULL AND tipo = 'casa') OR (edificio_id IS NOT NULL AND tipo = 'departamento')`

## App `accesos`

### `accesos_rol` — Rol

Tipo de participación de una persona: en una vivienda o en el terreno.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `nombre` | varchar(30) | no | UK | mín. 3 caracteres |
| `descripcion` | varchar(120) | no |  |  |
| `ambito` | varchar(10) | no |  | vivienda \| terreno |
| `puede_otorgar` | bool | no |  | por defecto False |

### `accesos_puntoacceso` — PuntoAcceso

Entrada del terreno, acceso de un edificio o puerta de una vivienda.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `nombre` | varchar(80) | no |  | mín. 3 caracteres |
| `tipo` | varchar(10) | no |  | peatonal \| vehicular \| puerta |
| `terreno_id` | bigint | no | FK → `viviendas_terreno` | ON DELETE PROTECT (Django) |
| `edificio_id` | bigint | sí | FK → `viviendas_edificio` | ON DELETE PROTECT (Django) |
| `vivienda_id` | bigint | sí | FK → `viviendas_vivienda` | ON DELETE PROTECT (Django) |
| `latitud` | decimal(9,6) | sí |  |  |
| `longitud` | decimal(9,6) | sí |  |  |
| `activo` | bool | no |  | por defecto True |

- **CHECK** `punto_edificio_o_vivienda_no_ambos`: `edificio_id IS NULL OR vivienda_id IS NULL`

### `accesos_autorizacion` — Autorizacion

Vínculo de una persona con un terreno y, si corresponde, con una vivienda, según su rol.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `persona_id` | bigint | no | FK → `personas_persona` | ON DELETE CASCADE (Django) |
| `terreno_id` | bigint | no | FK → `viviendas_terreno` | ON DELETE PROTECT (Django) |
| `vivienda_id` | bigint | sí | FK → `viviendas_vivienda` | ON DELETE PROTECT (Django) |
| `rol_id` | bigint | no | FK → `accesos_rol` | ON DELETE PROTECT (Django) |
| `otorgada_por_id` | bigint | sí | FK → `personas_persona` | ON DELETE SET NULL (Django) |
| `fecha_inicio` | date | no |  |  |
| `fecha_fin` | date | sí |  |  |
| `activa` | bool | no |  | por defecto True |

- **CHECK** `autorizacion_fecha_fin_posterior`: `fecha_fin IS NULL OR fecha_fin >= fecha_inicio`

### `accesos_autorizacionpunto` — AutorizacionPunto

Puntos de acceso por los que puede pasar quien tiene la autorización (N:M).

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `autorizacion_id` | bigint | no | FK → `accesos_autorizacion` | ON DELETE CASCADE (Django) |
| `punto_acceso_id` | bigint | no | FK → `accesos_puntoacceso` | ON DELETE CASCADE (Django) |

- **UNIQUE** `autorizacion_punto_unico` (autorizacion, punto_acceso)

### `accesos_registroacceso` — RegistroAcceso

Historial de intentos: quién, por dónde, cuándo y con qué resultado.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `fecha_hora` | datetime(6) | no |  |  |
| `punto_acceso_id` | bigint | no | FK → `accesos_puntoacceso` | ON DELETE PROTECT (Django) |
| `sentido` | varchar(10) | no |  | entrada \| salida · por defecto entrada |
| `medio` | varchar(10) | no |  | uid \| movil \| qr |
| `persona_id` | bigint | sí | FK → `personas_persona` | ON DELETE SET NULL (Django) |
| `credencial_id` | bigint | sí | FK → `personas_credencial` | ON DELETE SET NULL (Django) |
| `uid_recibido` | varchar(32) | sí |  |  |
| `autorizacion_id` | bigint | sí | FK → `accesos_autorizacion` | ON DELETE SET NULL (Django) |
| `resultado` | varchar(10) | no |  | permitido \| denegado |
| `motivo` | varchar(120) | sí |  |  |
| `distancia_m` | decimal(8,2) | sí |  |  |
| `invitacion_id` | bigint | sí | FK → `accesos_invitacion` | ON DELETE SET NULL (Django) |

- **Índice** en `fecha_hora`
- Orden predeterminado: -fecha_hora, -id

### `accesos_aperturadispositivo` — AperturaDispositivo

Confirmación del dispositivo físico (prevista para la integración).

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `registro_id` | bigint | no | FK → `accesos_registroacceso` · UK | ON DELETE CASCADE (Django) |
| `fecha_hora` | datetime(6) | no |  |  |
| `estado` | varchar(15) | no |  | abrio \| no_abrio \| sin_respuesta |

### `accesos_dispositivo` — Dispositivo

Lector UID simulado, instalado en un punto de acceso.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `nombre` | varchar(80) | no |  | mín. 3 caracteres |
| `punto_acceso_id` | bigint | no | FK → `accesos_puntoacceso` | ON DELETE PROTECT (Django) |
| `clave_hash` | varchar(64) | no | UK |  |
| `activo` | bool | no |  | por defecto True |
| `creado_en` | datetime(6) | no |  |  |

- Orden predeterminado: id

### `accesos_invitacion` — Invitacion

Invitación QR de un solo uso para un amigo (sin cuenta), pedida por el propietario administrador.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `solicitante_id` | bigint | no | FK → `personas_persona` | ON DELETE PROTECT (Django) |
| `nombre_invitado` | varchar(80) | no |  | mín. 3 caracteres |
| `punto_acceso_id` | bigint | no | FK → `accesos_puntoacceso` | ON DELETE PROTECT (Django) |
| `codigo` | varchar(64) | no | UK |  |
| `emitida_en` | datetime(6) | no |  |  |
| `duracion_minutos` | int UNSIGNED | no |  | ≥ 1 · ≤ 1440 |
| `vence_en` | datetime(6) | no |  |  |
| `estado` | varchar(10) | no |  | vigente \| utilizada \| revocada · por defecto vigente |
| `usada_en` | datetime(6) | sí |  |  |
| `revocada_en` | datetime(6) | sí |  |  |
| `revocada_por_id` | int | sí | FK → `auth_user` | ON DELETE SET NULL (Django) |

- **CHECK** `invitacion_vence_despues_de_emitir`: `vence_en > emitida_en`
- Orden predeterminado: -emitida_en, -id

### `accesos_ajusteduracion` — AjusteDuracion

Auditoría: quién cambió una duración, cuándo y los valores anterior y nuevo.

| Columna | Tipo | Nulo | Clave | Detalle |
|---|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | no | PK |  |
| `fecha_hora` | datetime(6) | no |  |  |
| `cambiado_por_id` | int | no | FK → `auth_user` | ON DELETE PROTECT (Django) |
| `terreno_id` | bigint | no | FK → `viviendas_terreno` | ON DELETE PROTECT (Django) |
| `invitacion_id` | bigint | sí | FK → `accesos_invitacion` | ON DELETE PROTECT (Django) |
| `anterior_minutos` | int UNSIGNED | no |  |  |
| `nuevo_minutos` | int UNSIGNED | no |  |  |

- Orden predeterminado: -fecha_hora, -id
