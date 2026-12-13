# SmartConnect · API de acceso residencial

Proyecto de Programación Back End
API REST con **Django** y **Django REST Framework**, probada en Apidog.

**Equipo:**

| Módulo | Rama | Responsable |
|---|---|---|
| CRUD Personas | `feature/personas` | Matías Cavieres Mora |
| CRUD Viviendas | `feature/viviendas` | Matías Quiroz Nuñez |
| CRUD Terrenos | `feature/terrenos` | Matías Quiroz Nuñez |
| CRUD Puntos de acceso | `feature/puntos-acceso` | Matías Quiroz Nuñez |
| Login JWT y permisos | `feature/jwt-permisos` | Matías Quiroz Nuñez |
| Operación: asignar persona a vivienda | `feature/asignaciones` | Matías Cavieres Mora |
| Documentación, ER v4 y colección Apidog | `feature/documentacion` | Matías Cavieres Mora |
| Registro con aprobación, llaves e historial | `feature/registro-llaves` | Matías Cavieres Mora |
| Semillas, intentos de acceso e historial paginado | `feature/intentos-acceso` | Matías Cavieres Mora |

---

## 1. Problemática

SmartConnect centraliza el acceso a varios **terrenos** o conjuntos residenciales
cercados. Cada terreno tiene un **administrador**, varios **puntos de acceso**
(peatonales, rejas vehiculares, portones) y contiene **casas** o **departamentos**
dentro de edificios.

Una persona puede estar vinculada con varias viviendas, en uno o varios terrenos, y
una misma vivienda puede tener varias personas: el **propietario administrador**,
otros **propietarios**, **arrendatarios** y quienes **conviven** ahí. Los terrenos
también tienen **trabajadores** que necesitan entrar aunque no tengan vivienda.

Las personas entran con una **credencial RFID** (tarjeta o llavero) o pidiendo una
apertura desde una **app**. La API debe recibir la solicitud, identificar el medio y
el punto de acceso, comprobar si la persona está autorizada para **ese punto** y
**registrar el resultado** (permitido o denegado), para luego consultar quién intentó
entrar, por dónde, cuándo y con qué resultado.

### Respuestas a las preguntas de diseño

**¿Una vivienda puede tener varios propietarios?**
Sí. La relación Persona–Vivienda es **N:M** y se resuelve con **Autorizacion**, que
indica el **rol** de la persona en esa vivienda: `propietario_admin`, `propietario`,
`arrendatario` o `residente`. El rol depende de la vivienda: una persona puede ser
propietaria de una casa y arrendataria de un departamento en otro terreno.

**¿Qué relación tiene una credencial con una persona?**
Cada credencial es **personal**: tiene **un solo titular**, y una persona puede tener
**varias** (tarjeta, llavero). Es **1:N**. No se comparten, para que el historial
siempre sepa quién pasó. Tiene un estado (`activa`, `bloqueada`, `perdida`), así que
se desactiva sin borrarla.

**¿Qué punto de acceso pertenece a una vivienda y cuál es compartido?**
Todo punto pertenece a un **terreno**. Si solo tiene terreno, es una **entrada
compartida** del terreno. Si tiene **edificio**, es un acceso de esa torre (hall).
Si tiene **vivienda**, es la puerta privada de esa casa o departamento.

### Supuestos del equipo

1. Solo se usan **datos ficticios** (nombres, RUT con dígito verificador válido, correos `@smartconnect.test`).
2. RUT y email de una persona son únicos.
3. Cada **terreno** tiene **un administrador** (`Terreno.administrador`). Una persona puede administrar varios terrenos.
4. Una **casa** va directo en el terreno. Un **departamento** está dentro de un **edificio** del terreno.
5. Toda relación de una persona con una vivienda o un terreno es una **Autorizacion** con un **Rol**.
6. Cada vivienda tiene un **propietario administrador**, que incorpora a las demás personas (`otorgada_por`).
7. Quien **convive** sin ser dueño ni arrendatario (pareja, hijos) tiene el rol **`residente`**.
8. Un **trabajador** se vincula al **terreno** sin vivienda (`vivienda = null`). Puede tener acceso a las entradas y a los halls de uno o varios edificios.
9. **Administrar el terreno** (`Terreno.administrador`) y **administrar las personas de una vivienda** (rol `propietario_admin`) son responsabilidades distintas.
10. Una persona solo puede pasar por los **puntos asignados** a su autorización (AutorizacionPunto), mientras esté **vigente**. Si no, se **deniega**.
11. Todos los intentos, permitidos o denegados, se guardan en **RegistroAcceso**, incluso con una **credencial desconocida** (se guarda el UID recibido y el motivo).
12. La **cercanía** desde la app se **simula** por ahora (`distancia_m`). La confirmación física de apertura (**AperturaDispositivo**) queda prevista para la integración.
13. **Login con JWT (Entrega 2)**: cada cuenta de Django (`User`) se vincula con **una** persona (`Persona.usuario`, 1 : 0..1). Las cuentas se crean en Django Admin o con `cargar_datos`. Una cuenta sin persona (o con la persona desactivada) puede iniciar sesión pero no ve ni cambia nada.
14. **El JWT identifica; los permisos deciden.** Alcance de cada actor:
    - *Personal de SmartConnect* (`is_staff`): ve y administra todo. Es el único que crea o borra terrenos, borra personas y cambia el administrador de un terreno.
    - *Administrador del terreno* (`Terreno.administrador`): administra el terreno, sus viviendas y sus puntos de acceso, y ve a las personas vinculadas a su terreno. **No** asigna personas a las viviendas (supuesto 9), pero **aprueba** a quien se registra pidiendo una vivienda de su terreno y puede desactivarlo (supuestos 18 y 19).
    - *Propietario administrador* (rol `propietario_admin`): asigna y revoca personas **solo en las viviendas que administra**.
    - *Cualquier otra persona*: ve únicamente lo que la vincula (sus viviendas, su terreno, los puntos que tiene permitidos) y edita sus propios datos de contacto.
15. Solo cuentan las autorizaciones **vigentes** (activas y con fecha de hoy dentro del rango): un arriendo vencido o revocado no da alcance.
16. Cada vivienda tiene un solo propietario administrador. Lo asigna el personal de SmartConnect o el administrador del terreno al aprobar su registro; después él incorpora a los demás.
17. Un propietario administrador no puede dar acceso por puntos que él mismo no tiene en esa vivienda.
18. **Registro con aprobación**: cualquiera puede crear su cuenta pidiendo una vivienda y un rol, pero queda **desactivada** hasta que el administrador de ese terreno verifique su documento (`documento_verificado`) y la active. Por ahora el documento no se sube: el administrador solo deja constancia de que lo revisó.
19. `activo` de la persona y de su cuenta van juntos. Una persona desactivada no puede hacer login ni pasar por ningún punto, pero sus asignaciones se conservan. El administrador de un terreno no puede desactivar a alguien que también tiene vínculos en otro terreno.
20. **Llaves**: el propietario administrador puede crear la cuenta de otra persona (rol `invitado`) para **su** vivienda sin aprobación del administrador, con a lo más sus mismos puntos y con vencimiento opcional. Ve sus movimientos en el historial y la puede revocar.
21. **Intentos de acceso**: la persona sale del token; el cliente solo dice qué acceso quiere. El servidor decide el resultado, pone la fecha y **siempre** guarda el intento (permitido o denegado, con su motivo). Responde 201 en ambos casos.
22. La app se **simula** desde Apidog: los intentos por `POST /api/accesos/movil/` quedan con `medio = movil` (los medios son `uid`, `movil` y `qr`; el servidor lo decide según la ruta, nunca el cliente). Un `permitido` no confirma que se abrió una puerta física.
23. El historial **no se edita ni se borra** por la API (405), ni siquiera el personal. El propietario administrador ve sus intentos y los de quienes recibió acceso de él, no todo el terreno.

---

## 2. Diagrama Entidad–Relación

![Diagrama ER](docs/diagrama_er_v7.png)

Fuente editable: [`docs/diagrama_er_v7.svg`](docs/diagrama_er_v7.svg). Se regenera con `python docs/generar_diagrama_er.py`, que antes de dibujar compara cada tabla con los modelos y se detiene si falta o sobra una columna. Modelo físico (tipos MariaDB, nulos, claves y restricciones de cada tabla): [`docs/modelo_fisico.md`](docs/modelo_fisico.md), generado con `python docs/generar_modelo_fisico.py`.

- **v7** (cierre, sobre la v6): `RegistroAcceso.medio` pasa a `uid | movil | qr` (migración `accesos/0004` convierte `rfid → uid` y `app → movil`) y suma `distancia_m` e `invitacion_id`. Tablas nuevas: `Dispositivo` (lector UID con clave propia guardada como hash SHA-256), `Invitacion` (QR de un solo uso para un amigo sin cuenta, con vencimiento) y `AjusteDuracion` (auditoría de quién cambió la duración). `Terreno.duracion_invitacion_minutos` guarda la duración predeterminada (30 min, entre 1 y 1440). Rol nuevo `operador` (ámbito terreno, solo consulta).

- **v6** (sobre la v5): `RegistroAcceso` es cada **intento de acceso** que registra `POST /api/intentos-acceso/`, con persona, punto, fecha, resultado, motivo y la autorización que lo justificó. El historial se ordena por `fecha_hora` y luego `id` (migración `accesos/0002`). No hay tablas nuevas: el modelo ya tenía las relaciones que pide la clase 4 (persona ↔ cuenta de Django, punto ↔ terreno, autorización ↔ persona y punto, intento ↔ persona, punto, fecha y resultado).
- **v5** (sobre la v4): `Persona.documento_verificado` (el administrador del terreno revisó el documento de quien se registró; por ahora no se sube ningún archivo) y el rol `invitado` para las llaves. No hay tablas nuevas.
- **v4** (sobre la v3): `Persona.usuario_id` → `auth_user` (cuenta de login, 1 : 0..1). Los permisos se calculan con `Autorizacion` y `Terreno.administrador`.

Las versiones anteriores quedan en `docs/diagrama_er_v6.*`, `docs/diagrama_er_v5.*`, `docs/diagrama_er_v4.*` y `docs/diagrama_er_v3.*`.

### Entidades

| Entidad | Qué guarda |
|---|---|
| Persona | Datos ficticios de quienes participan en el sistema y, si tiene, su cuenta de login |
| Credencial | UID RFID único, titular y estado |
| Terreno | Conjunto residencial cercado, su administrador y ubicación |
| Edificio | Torre o block dentro de un terreno (solo para departamentos) |
| Vivienda | Casa o departamento, su terreno y su edificio |
| Rol | Tipo de participación y su ámbito (vivienda o terreno) |
| Autorizacion | Vínculo de una persona con un terreno y, si corresponde, con una vivienda |
| AutorizacionPunto | Puntos de acceso que permite cada autorización (N:M) |
| PuntoAcceso | Entradas del terreno, accesos de edificio y puertas de vivienda |
| RegistroAcceso | Cada **intento de acceso** (`POST /api/intentos-acceso/`): quién, por dónde, cuándo, medio, resultado y motivo |
| AperturaDispositivo | Confirmación de que el dispositivo abrió (prevista, para la integración) |
| Dispositivo | Lector UID simulado instalado en un punto de acceso, con su clave guardada como hash SHA-256 |
| Invitacion | Invitación QR de un solo uso: solicitante, invitado (sin cuenta), acceso, código, emisión, duración, vencimiento y estado |
| AjusteDuracion | Auditoría de cada cambio de duración: quién, cuándo, terreno, invitación y minutos anterior y nuevo |

### Roles

| Rol | Ámbito | Puede otorgar | Descripción |
|---|---|---|---|
| `propietario_admin` | vivienda | sí | Dueño que administra las personas de su vivienda |
| `propietario` | vivienda | no | Copropietario |
| `arrendatario` | vivienda | no | Arrienda la vivienda |
| `residente` | vivienda | no | Convive sin ser dueño ni arrendatario |
| `trabajador` | terreno | no | Conserje, guardia, jardinero… sin vivienda |
| `invitado` | vivienda | no | Llave que entrega el propietario administrador (visita, nana, familiar), sin aprobación del administrador |
| `operador` | terreno | no | Opera la caseta: consulta los maestros de su terreno, no los modifica |

### Relaciones y cardinalidades

| Relación | Cardinalidad | Por qué |
|---|---|---|
| Persona — auth_user (cuenta) | **0..1 : 0..1** | Una persona puede tener una cuenta de login y cada cuenta es de una sola persona. |
| Persona (administrador) — Terreno | **1 : 0..N** | Cada terreno tiene un administrador. Una persona puede administrar varios. |
| Terreno — Edificio | **1 : 0..N** | Un terreno de casas no tiene edificios. |
| Terreno — Vivienda | **1 : 0..N** | Toda vivienda está en un terreno. |
| Edificio — Vivienda | **0..1 : 0..N** | Un departamento está en un edificio. Una casa no. |
| Persona — Autorizacion | **1 : 0..N** | Una persona puede estar vinculada con varias viviendas y terrenos. |
| Vivienda — Autorizacion | **0..1 : 0..N** | Una vivienda tiene varias personas. Un trabajador no tiene vivienda. |
| Terreno — Autorizacion | **1 : 0..N** | Toda autorización es de un terreno. |
| Rol — Autorizacion | **1 : 0..N** | Cada vínculo tiene un rol. |
| Persona (otorga) — Autorizacion | **0..1 : 0..N** | El propietario administrador incorpora a otras personas. |
| Autorizacion — AutorizacionPunto — PuntoAcceso | **N:M** | Cada autorización permite uno o más puntos, y un punto está en muchas autorizaciones. |
| Terreno / Edificio / Vivienda — PuntoAcceso | **1 / 0..1 / 0..1 : 0..N** | Entrada del terreno, acceso de edificio o puerta de vivienda. |
| Persona — Credencial | **1 : 0..N** | Credencial personal, no compartida. |
| PuntoAcceso — RegistroAcceso | **1 : 0..N** | Todo intento ocurre en un punto. |
| Persona / Credencial / Autorizacion — RegistroAcceso | **0..1 : 0..N** | Se guardan cuando se conocen. Con una credencial desconocida quedan en null y se guarda `uid_recibido`. |
| RegistroAcceso — AperturaDispositivo | **1 : 0..1** | Autorizar y confirmar que abrió son eventos distintos. |
| PuntoAcceso — Dispositivo | **1 : 0..N** | Cada lector está instalado en un punto; un punto puede tener varios lectores. |
| Persona (solicitante) — Invitacion | **1 : 0..N** | El propietario administrador pide invitaciones para sus amigos. |
| PuntoAcceso — Invitacion | **1 : 0..N** | Cada invitación sirve para un solo acceso. |
| Invitacion — RegistroAcceso | **0..1 : 0..N** | Los canjes (permitidos y rechazados) guardan la invitación, nunca el código. |
| Terreno / Invitacion / Cuenta — AjusteDuracion | **1 / 0..1 / 1 : 0..N** | Cada cambio de duración (predeterminada o de una invitación) queda auditado con quién lo hizo. |

### Decisiones de diseño

- **Autorizacion + Rol en vez de un propietario fijo en Vivienda**: una vivienda tiene varias personas con roles distintos, y el rol depende de la vivienda.
- **Trabajador con `vivienda = null`**: se vincula al terreno, y sus puntos definen si entra a uno o a varios edificios.
- **AutorizacionPunto (N:M)**: el acceso se da **punto por punto**. Así una persona puede entrar por la peatonal y ser denegada en la reja vehicular.
- **Edificio opcional**: el mismo modelo sirve para terrenos de casas, de departamentos o mixtos.
- **Administrador del terreno ≠ propietario administrador**: uno gestiona el terreno y sus trabajadores, el otro las personas de su vivienda.
- **Credencial personal**: se comparten los permisos, no las tarjetas. Así el historial siempre sabe quién pasó.
- **RegistroAcceso guarda también los rechazos** con su `motivo` y el `uid_recibido`, para responder "quién intentó entrar, por dónde, cuándo y con qué resultado".
- **AperturaDispositivo separado**: que la API autorice no significa que la puerta abrió.

### Regla de acceso

Una persona puede pasar por un punto si tiene una **credencial activa** (o usa la app)
y una **Autorizacion vigente** que incluya **ese punto**. Vigente significa
`activa = true` y la fecha de hoy entre `fecha_inicio` y `fecha_fin` (si `fecha_fin`
está vacía, no vence). Si el punto no está asignado, el intento queda **denegado**
con su motivo.

### Situaciones del documento

| Situación | Cómo se representa |
|---|---|
| Persona con viviendas en dos terrenos | Dos Autorizaciones, cada una con su terreno, vivienda y rol |
| Propietario administrador incorpora a un arrendatario | Autorizacion rol `arrendatario` con `otorgada_por` = propietario admin |
| Una persona administra varios terrenos | Varios Terreno con el mismo `administrador` |
| Trabajador sin vivienda | Autorizacion rol `trabajador`, `vivienda = null`, con sus puntos |
| Entra por un acceso y lo deniegan en otro | Un punto está en AutorizacionPunto y el otro no: `permitido` / `denegado` |
| Historial por persona, terreno, punto y fecha | Filtros sobre RegistroAcceso (`persona`, `punto_acceso → terreno`, `fecha_hora`) |

---

## 3. Base de datos inicial

Implementa el **diagrama entidad–relación** con Django 6.1 + Django REST Framework 3.18 sobre SQLite.

### Levantar el proyecto

```bash
python3 -m venv .venv
source .venv/bin/activate          # PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
cp .env.example .env               # PowerShell: copy .env.example .env  → luego escribe tu SECRET_KEY en .env
python manage.py migrate           # crea la BD desde las migraciones
python manage.py cargar_datos      # carga los datos ficticios y las cuentas de login
python manage.py semillas          # opcional: ~100 registros demo por tabla maestra (repetible, no duplica)
python manage.py runserver
```

`requirements.txt` incluye `djangorestframework-simplejwt` (JWT) y `whitenoise` (archivos estáticos con `DEBUG=False`). Si ya tenías el entorno armado, ejecuta de nuevo `python -m pip install -r requirements.txt`.

**Configuración (`.env`)**: la clave secreta, `DEBUG`, los hosts permitidos y la base de datos se leen de variables de entorno (`config/entorno.py`). En local se escriben en `.env` (copia de [`.env.example`](.env.example)); ese archivo **no** se sube a GitHub. Para generar una `SECRET_KEY`: `python -c "import secrets; print(secrets.token_urlsafe(50))"`. En local puedes usar `DEBUG=True`; en AWS siempre `DEBUG=False`.

Para borrar todo y volver a cargar: `python manage.py cargar_datos --reset` (también borra las cuentas creadas al probar el registro y las llaves; los superusuarios y el personal se conservan).
Para ver los datos en el admin de Django: `python manage.py createsuperuser` y después entrar a `http://127.0.0.1:8000/admin/`.

### Apps y tablas

| App | Modelos (tablas) |
|---|---|
| `personas` | Persona, Credencial |
| `viviendas` | Terreno, Edificio, Vivienda |
| `accesos` | Rol, PuntoAcceso, Autorizacion, AutorizacionPunto, RegistroAcceso, AperturaDispositivo, Dispositivo, Invitacion, AjusteDuracion |

- Esquema SQL generado desde las migraciones: [`docs/esquema_inicial.sql`](docs/esquema_inicial.sql) · modelo físico: [`docs/modelo_fisico.md`](docs/modelo_fisico.md)
- Datos ficticios exportados: [`docs/datos_iniciales.json`](docs/datos_iniciales.json) (incluye las cuentas de login; se cargan en una base recién migrada con `python manage.py loaddata docs/datos_iniciales.json`)

### Reglas que valida la base de datos

| Regla | Dónde |
|---|---|
| RUT, email, UID de credencial, código de terreno y de vivienda son únicos | `unique=True` |
| Un edificio no repite su nombre dentro del terreno | `UniqueConstraint` |
| Una **casa** no tiene edificio y un **departamento** sí | `CheckConstraint` |
| Un punto de acceso es del terreno, de un edificio **o** de una vivienda, nunca de ambos | `CheckConstraint` |
| `fecha_fin` no puede ser anterior a `fecha_inicio` | `CheckConstraint` |
| Una autorización no repite el mismo punto | `UniqueConstraint` |
| Una cuenta de login pertenece a una sola persona | `Persona.usuario` es `OneToOneField` |
| Un rol de ámbito vivienda exige `vivienda_id`; `trabajador` no lleva vivienda | `Autorizacion.clean()` |
| La vivienda, el edificio y los puntos deben ser del mismo terreno | `clean()` |
| No se puede dar acceso a la puerta de otra vivienda | `AutorizacionPunto.clean()` |
| No se borra una persona, un terreno o un punto con historial | `on_delete=PROTECT` |
| El código de una invitación y la clave (hash) de un lector son únicos | `unique=True` |
| Una invitación vence después de emitirse; dura entre 1 y 1440 minutos | `CheckConstraint` + validadores |

### Datos ficticios cargados

| Tabla | Cantidad | Ejemplos |
|---|---|---|
| Persona | 8 | Carlos (admin), Ana, Benjamín, Sofía, Pedro, Ema, Valentina, Lucas |
| Terreno | 2 | Condominio Los Robles, Condominio El Bosque (ambos administrados por Carlos) |
| Edificio | 2 | Torre A, Torre B (Los Robles) |
| Vivienda | 5 | Deptos A-101, A-102, B-201 · Casa 7, Casa 3 (El Bosque) |
| Rol | 7 | propietario_admin, propietario, arrendatario, residente, trabajador, invitado, operador |
| PuntoAcceso | 10 | Peatonal Norte, Reja Vehicular, Portón Sur, Hall Torre A/B, Puerta A-101/A-102, Portón Principal, Peatonal El Bosque, Puerta Casa 7 |
| Autorizacion | 9 | Ana (prop. admin ×2), Benjamín (arrendatario + prop. admin en otro terreno), Sofía (trabajadora), Pedro, Ema (residente), Valentina, Lucas (vencida) |
| AutorizacionPunto | 28 | Puntos permitidos de cada autorización |
| Credencial | 9 | Tarjetas y llaveros (la de Lucas, bloqueada) |
| RegistroAcceso | 13 | Permitidos y denegados: 8 por `uid` (incluye credencial desconocida) y 5 por `movil` con distancia |
| Dispositivo | 4 | Lectores UID en Peatonal Norte, Hall Torre A, Portón Principal y Puerta Casa 7 |
| AperturaDispositivo | 7 | `abrio` y un `sin_respuesta` |
| Cuentas de login | 9 | Una por persona (`carlos`, `ana`, `benja`, `sofi`, `pedro`, `ema`, `vale`, `lucas`) y `admin` (personal de SmartConnect). Contraseña de todas: `Hola132!` |

### Situaciones del documento en los datos

| Situación | Datos |
|---|---|
| Persona con viviendas en dos terrenos | Benjamín: `arrendatario` del A-101 (Los Robles) y `propietario_admin` de la Casa 3 (El Bosque) |
| Propietario administrador incorpora a un arrendatario | Ana → Benjamín en el A-101 (`otorgada_por` = Ana) |
| Persona que administra varios terrenos | Carlos administra Los Robles y El Bosque |
| Trabajador sin vivienda | Sofía: `trabajador`, sin vivienda, con Peatonal Norte, Hall Torre A y Hall Torre B |
| Entra por un acceso y lo deniegan en otro | Sofía: Peatonal Norte **permitido** y Reja Vehicular **denegado** ("Punto de acceso no autorizado") |
| Quien convive sin ser dueño ni arrendatario | Ema: `residente` de la Casa 7, autorizada por su papá Pedro |
| Credencial desconocida | UID `04FFFFFFFF` en la Peatonal Norte, denegado ("Credencial desconocida") |
| Historial por persona, terreno, punto y fecha | 13 intentos de ayer en 2 terrenos y 7 puntos distintos |

---

## 4. Cuatro CRUD maestros

Todas las rutas **exigen token JWT** (sección 5). Cada recurso permite listar, ver detalle, crear, actualizar (PUT y PATCH) y eliminar.

| Recurso | Rutas | Filtros |
|---|---|---|
| **Personas** | `GET/POST /api/personas/` · `GET/PUT/PATCH/DELETE /api/personas/{id}/` | `?buscar=texto&activo=true` |
| **Terrenos** | `GET/POST /api/terrenos/` · `GET/PUT/PATCH/DELETE /api/terrenos/{id}/` | `?buscar=texto&administrador=1&activo=true` |
| **Viviendas** | `GET/POST /api/viviendas/` · `GET/PUT/PATCH/DELETE /api/viviendas/{id}/` | `?terreno=1&edificio=1&tipo=casa&activa=true` |
| **Puntos de acceso** | `GET/POST /api/puntos-acceso/` · `GET/PUT/PATCH/DELETE /api/puntos-acceso/{id}/` | `?terreno=1&edificio=1&vivienda=1&tipo=peatonal&ambito=vivienda&activo=true&buscar=texto` |
| Apoyo | `GET /api/edificios/` (solo lectura) | |

### Qué valida cada CRUD

**Personas** (`personas/serializers.py`)
- El RUT se acepta como `18765432-7` o `18.765.432-7`, se valida el **dígito verificador** y se guarda con puntos.
- RUT y email únicos. El email se guarda en minúsculas.
- El detalle muestra los **vínculos** de la persona: rol, terreno, vivienda y si está vigente.

**Terrenos** (`viviendas/serializers.py`)
- El código se guarda en mayúsculas y es único **sin distinguir mayúsculas** (`tr-robles` = `TR-ROBLES`).
- El administrador debe ser una persona **activa**.
- Latitud (−90 a 90) y longitud (−180 a 180) se informan **juntas** o ninguna, también en PATCH.
- El detalle muestra los edificios, el total de viviendas y el total de puntos de acceso.

**Viviendas** (`viviendas/serializers.py`)
- Una **casa** no lleva edificio, un **departamento** sí.
- El edificio debe ser **del mismo terreno**. También se valida en PATCH, combinando con los datos actuales.
- El código se guarda en mayúsculas y es único sin distinguir mayúsculas. El detalle muestra las **personas** de la vivienda con su rol.

**Puntos de acceso** (`accesos/serializers.py`)
- Un punto es del terreno, de **un edificio o de una vivienda**, nunca de ambos, y el edificio o la vivienda deben ser del mismo terreno.
- El nombre no se repite dentro de un terreno. Latitud y longitud van juntas.
- Un punto ya asignado a autorizaciones **no se cambia** de terreno ni de vivienda: se desactiva.
- El detalle muestra el `ambito` (terreno, edificio o vivienda) y las **personas autorizadas** (autorizaciones vigentes que lo incluyen).

**Todos:** si se intenta borrar algo con datos relacionados (una persona con credenciales o autorizaciones, un terreno con viviendas, una vivienda con personas, un punto asignado o con historial), la API responde **409 Conflict** con un mensaje, en vez de un error 500. Lo correcto en ese caso es desactivar con `PATCH {"activo": false}` (`"activa"` en viviendas).

---

## 5. Login JWT y permisos

### Obtener y usar el token (Apidog)

```
POST /api/token/            {"username": "ana", "password": "Hola132!"}   ->  200 {"access": "...", "refresh": "..."}
GET  /api/viviendas/        Authorization: Bearer <access>                 ->  200
POST /api/token/refresh/    {"refresh": "<refresh>"}                       ->  200 {"access": "..."}
```

El `access` dura 30 minutos y el `refresh` 1 día (`SIMPLE_JWT` en `config/settings.py`). Sin token, con un token inválido o con el `refresh` usado como `access`, la API responde **401**.

### Cuentas de prueba (contraseña `Hola132!` en local; en AWS, la `CLAVE_PRUEBA` del servidor)

| Cuenta | Quién es | Qué puede hacer |
|---|---|---|
| `admin` | Personal de SmartConnect (`is_staff`) | Todo |
| `carlos` | Administrador de Los Robles y El Bosque | Gestiona terrenos, viviendas y puntos de **sus** terrenos |
| `ana` | Propietaria admin de A-101 y A-102 | Asigna y revoca personas en **esas** viviendas |
| `benja` | Arrendatario de A-101 y propietario admin de la Casa 3 | Asigna solo en la Casa 3 |
| `vale` | Propietaria admin de B-201 | Asigna solo en B-201 |
| `pedro` | Propietario admin de la Casa 7 | Asigna solo en la Casa 7 |
| `ema` | Residente de la Casa 7 | Ve lo suyo y edita sus datos de contacto |
| `sofi` | Trabajadora de Los Robles (sin vivienda) | Ve el terreno y los puntos que tiene permitidos |
| `lucas` | Arriendo vencido en B-201 | No tiene alcance (solo ve su asignación vencida) |

Para crear otra cuenta: `python manage.py createsuperuser` o Django Admin (`/admin/` → Users) y luego, en **Personas**, elegir esa cuenta en el campo *Usuario* de la persona.

### Qué decide cada respuesta

| Situación | Respuesta |
|---|---|
| Sin token o token inválido | **401** |
| Token válido, acción permitida | **200 / 201 / 204**, con el resultado guardado |
| Token válido, **listado** | Solo los registros que la persona puede ver |
| Token válido, **un registro** o acción fuera de su alcance | **403** |

| Recurso | Quién lo ve | Quién lo crea | Quién lo modifica | Quién lo elimina |
|---|---|---|---|---|
| Terreno | Personal, su administrador y quien tenga autorización vigente en él | Personal | Personal o su administrador (solo el personal cambia el administrador) | Personal |
| Vivienda | Personal, administrador del terreno y personas con autorización vigente en ella | Personal o administrador del terreno | Personal o administrador del terreno | Personal o administrador del terreno |
| Punto de acceso | Personal, administrador del terreno y personas que lo tienen permitido | Personal o administrador del terreno | Personal o administrador del terreno | Personal o administrador del terreno |
| Persona | Personal, ella misma y quienes administra (terreno o vivienda) | Personal, administradores de terreno y propietarios administradores · cualquiera con `/api/registro/` (queda pendiente) | Personal, ella misma o el administrador de su terreno (RUT y `documento_verificado`: personal o administrador; `activo`: con `/activar/` y `/desactivar/`) | Personal |
| Llave | Quien la entregó, la persona invitada, el administrador del terreno y el personal | Propietario administrador de **esa** vivienda (o personal) | Se revoca en `/api/asignaciones/{id}/revocar/` | No se borra |
| Registro de acceso | Lo suyo, lo de quienes recibieron acceso de ella (llaves, arrendatarios) y, para el administrador, todo su terreno | Lo genera el sistema de acceso | Nadie | Nadie |

Las reglas están en `config/permisos.py`; cada ViewSet declara su política.

---

## 6. Operación del negocio: asignar una persona a una vivienda

`POST /api/asignaciones/`

```json
{"persona": 8, "vivienda": 2, "rol": "residente", "puntos_acceso": [1, 7]}
```

`rol` es el tipo de participación: `propietario_admin`, `propietario`, `arrendatario` o `residente`. `puntos_acceso` es opcional: si se omite, la persona queda vinculada pero sin accesos.

| Regla | Si no se cumple |
|---|---|
| El solicitante es el **propietario administrador vigente de esa vivienda** (o personal de SmartConnect) | **403** |
| La persona y la vivienda están activas, y el rol es de ámbito vivienda (no `trabajador`) | 400 |
| La persona **no está ya asignada** a esa vivienda (vigente) | 400 |
| La vivienda no tiene ya un propietario administrador (para asignar ese rol) | 400 |
| `fecha_fin` no es anterior a `fecha_inicio` ni a hoy | 400 |
| Los puntos son del terreno de la vivienda, están activos, no son la puerta de otra vivienda y el solicitante **los tiene** | 400 |

Al aceptar, la API guarda la autorización con `otorgada_por` = el solicitante y el terreno de la vivienda, más los puntos permitidos, todo en una transacción. **Un rechazo no cambia la base de datos.**

Otras rutas: `GET /api/asignaciones/` (filtros `?vivienda=&persona=&rol=&activa=`) · `GET /api/asignaciones/{id}/` · `POST /api/asignaciones/{id}/revocar/` (queda en el historial con `activa = false`; a un propietario administrador solo lo revoca el personal). No hay PUT, PATCH ni DELETE: una asignación no se edita ni se borra.

---

## 7. Registro con aprobación, llaves e historial

### Registro: la persona crea su cuenta y queda pendiente

`POST /api/registro/` **sin token**:

```json
{"username": "marta", "password": "Hola132!", "rut": "18765432-7", "nombres": "Marta",
 "apellidos": "Lillo Rojas", "email": "marta@smartconnect.test", "telefono": "+56 9 8888 8888",
 "vivienda": "LR-A-102", "rol": "arrendatario"}
```

Crea la cuenta y la persona **desactivadas** (no puede hacer login) y una **solicitud** para esa vivienda: una `Autorizacion` con `activa = false` que nadie ha otorgado. `vivienda` es el código (quien se registra todavía no puede ver los id). `rol`: `propietario_admin`, `propietario`, `arrendatario` o `residente`.

| Regla | Si no se cumple |
|---|---|
| RUT con dígito verificador válido y no repetido; usuario y email no repetidos | 400 |
| Clave segura (validadores de Django: 8 caracteres, no solo números, no común, no parecida al usuario) | 400 |
| La vivienda existe y está activa; el rol es de vivienda (no `trabajador` ni `invitado`) | 400 |
| Si pide `propietario_admin`, la vivienda todavía no tiene uno | 400 |

### Aprobación: el administrador del terreno verifica y activa

1. `GET /api/personas/?activo=false`: el administrador ve a quienes pidieron una vivienda de **su** terreno.
2. `PATCH /api/personas/{id}/` con `{"documento_verificado": true}`: deja constancia de que revisó su documento.
3. `POST /api/personas/{id}/activar/`: activa la persona y su cuenta y aprueba la solicitud (`otorgada_por` = el administrador). Por defecto le da las **entradas comunes del terreno, el hall de su edificio y la puerta de su vivienda**; con `{"puntos_acceso": [1, 7]}` se eligen.
4. `POST /api/personas/{id}/desactivar/`: la desactiva. No puede hacer login ni pasar por ningún punto, pero sus asignaciones quedan guardadas. Se reactiva con `/activar/`, que no revive asignaciones revocadas.

| Regla | Si no se cumple |
|---|---|
| Solo el administrador de un terreno donde la persona pidió vivienda (o el personal) verifica y activa | 403 |
| No se activa sin `documento_verificado = true` | 400 |
| Al activar, la vivienda no tiene ya otro `propietario_admin` | 400 |
| Los puntos elegidos son del terreno y no son la puerta de otra vivienda (si uno falla, no se guarda nada) | 400 |
| Nadie se desactiva a sí mismo; a un administrador de terreno solo lo desactiva el personal | 403 |
| Si la persona tiene vínculos vigentes en **otro** terreno, el administrador no puede desactivarla (le quitaría esos accesos): revoca solo lo de su terreno | 403 |

### Llaves: el propietario administrador da acceso a su vivienda

`POST /api/llaves/` (con token de `ana`):

```json
{"vivienda": 1, "username": "rosa", "password": "Hola132!", "rut": "15111222-6", "nombres": "Rosa",
 "apellidos": "Campos Neira", "email": "rosa@smartconnect.test", "fecha_fin": null}
```

Crea la cuenta y la persona **activas** (sin pasar por el administrador) y una autorización con rol `invitado`, `otorgada_por` = quien entrega la llave. Es como pasarle una copia de las llaves, que se puede revocar y cuyos movimientos se ven en el historial.

| Regla | Si no se cumple |
|---|---|
| Solo el **propietario administrador de esa vivienda** (o el personal); se revisa antes que los datos, para no revelar si un RUT o email existe | 403 |
| Puntos: por defecto, los mismos que tiene quien la entrega en esa vivienda; si se eligen, deben ser **suyos**, del terreno y no la puerta de otra vivienda | 400 |
| `fecha_fin` es opcional (vacía = sin vencimiento) y no puede ser pasada | 400 |
| Mismos datos de cuenta que el registro (RUT, usuario, email, clave) | 400 |

`GET /api/llaves/` lista las llaves que entregó. Para quitarla: `POST /api/asignaciones/{id}/revocar/`; la cuenta sigue, pero ya no abre nada. Para dar acceso a una persona que **ya existe** se usa la operación de la sección 6 con `"rol": "invitado"`.

### Historial

Los movimientos de las llaves se ven en `GET /api/intentos-acceso/` (sección 8), con `?autorizacion=<id de la llave>`.

---

## 8. Semillas, intentos de acceso e historial

### Semillas: `python manage.py semillas`

Comando propio (`accesos/management/commands/semillas.py`) que agrega datos demo **sobre** los datos base:

| Tabla | Registros demo | Cómo se reconocen |
|---|---|---|
| Terreno | 100 | `TR-D001` … `TR-D100`, "Condominio Demo 001" … (id 1001–1100) |
| Vivienda | 100 | Una por terreno: departamento en "Torre 1" (impares) o casa (pares) |
| PuntoAcceso | 101 | "Acceso Principal D001" … y el "Portón de Servicio D001" (id 1101) |
| Persona | 113 | 100 propietarios administradores, 10 administradores de terreno y 3 de escenario |
| RegistroAcceso | 120 | Intentos de noviembre 2026 en TR-D001 a TR-D010 |

- **Relaciones válidas**: cada objeto pasa por `full_clean()` (las mismas reglas que la API): casas sin edificio, departamentos con edificio, puntos del mismo terreno, autorizaciones vigentes.
- **Escenarios de prueba** (clave `Hola132!`): `residente.demo` (solo el acceso principal de TR-D001), `trabajador.demo` (sin vivienda, principal y portón de servicio), `sinpermiso.demo` (sin ninguna autorización) y `admin.demo01` … `admin.demo10` (10 terrenos cada uno).
- **Se puede repetir**: cada registro tiene un identificador estable (id fijo desde 1001, código, RUT, usuario o fecha fija del intento). La segunda ejecución responde *"Las semillas ya estaban cargadas: no se duplicó nada."*
- Los datos demo no cambian lo que ven las cuentas base (Carlos, Ana…): están en otros terrenos.
- **Cierre** (UID, QR y operador), todo en TR-D001 y también sin duplicar:

| Qué | Detalle |
|---|---|
| Credenciales RFID | Una por residente demo (`05A0000001`…`05A0000100`) y las de los escenarios: `05D0000001` residente.demo, `05D0000002` trabajador.demo, `05D0000003` sinpermiso.demo (activas) y `05D0000004` (bloqueada) |
| Lectores UID | *Lector Principal D001* (acceso 1001, clave `lector-principal-d001-local`) y *Lector Servicio D001* (acceso 1101, clave `lector-servicio-d001-local`) |
| `propietario.demo` | Propietario administrador de la vivienda D001: puede crear invitaciones por el acceso 1001 |
| `operador.demo` | Operador de TR-D001: consulta sus maestros, no modifica |
| Invitaciones de ejemplo | Una **utilizada**, una **revocada** y una **vencida** (ninguna vigente: sus códigos no sirven para entrar). Las vigentes se crean desde la API |
| Duración | TR-D002 tiene 45 minutos, con su registro de auditoría (admin.demo01, 30 → 45) |
| Intentos | 9 más por UID y QR (permitidos y denegados), así el historial tiene los tres medios |

### Operación: registrar un intento de acceso

`POST /api/intentos-acceso/` con token (desde el cierre, hace lo mismo que `POST /api/accesos/movil/`, ver sección 11):

```json
{"acceso": 10}
```

Opcional `"sentido": "salida"`. Responde **201** con el intento guardado:

```json
{"id": 14, "acceso": 10, "acceso_nombre": "Puerta Casa 7", "fecha": "2026-12-01T18:30:12-03:00",
 "resultado": "permitido", "motivo": "Autorización vigente: residente", "persona_nombre": "Ema Fuentes Araya",
 "vivienda": "EB-C-07", "rol": "residente", "medio": "movil", "sentido": "entrada"}
```

| Paso | Regla | Si no se cumple |
|---|---|---|
| 1 | Token válido | **401** |
| 2 | La cuenta está vinculada a una persona activa (la persona **sale del token**, no del body) | **403** |
| 3 | El body trae `acceso` (número) y **no** trae `persona`, `resultado`, `motivo` ni `fecha`: eso lo decide el servidor | **400** |
| 4 | El punto de acceso existe | **404** |
| 5 | Decisión (`accesos/decision.py`): punto habilitado y autorización **vigente** de esa persona que incluya **ese** punto | **201** con `denegado` y su motivo |

Motivos de rechazo: *Punto de acceso deshabilitado* · *Punto de acceso no autorizado* (tiene vínculo con el terreno, pero no ese punto) · *Autorización vencida o revocada* · *Sin autorización en este terreno*.

**201 no significa "puede pasar"**: significa que el intento quedó registrado. Permitido o denegado se lee en `resultado`. Un `permitido` tampoco confirma que un dispositivo físico abrió (eso es `AperturaDispositivo`, previsto para la integración).

El historial **no se altera**: `PUT`, `PATCH` y `DELETE` responden **405** para todos, incluido el personal.

### Historial: `GET /api/intentos-acceso/`

1. **Primero** se limita a lo que el usuario puede ver: cada persona, sus intentos y los de quienes recibieron acceso de ella (sus llaves, sus arrendatarios); el administrador de terreno, todo lo de sus terrenos; el personal, todo. **Ser propietario administrador no da acceso a todo el historial del terreno.**
2. **Después** se aplican los filtros pedidos, así que nunca amplían el alcance: `?persona=`, `?acceso=`, `?resultado=permitido|denegado`, `?desde=AAAA-MM-DD`, `?hasta=AAAA-MM-DD`, `?terreno=`, `?autorizacion=`, `?medio=uid|movil|qr`. Un filtro mal escrito responde **400**.
3. Orden: **más reciente primero** (`-fecha_hora`) y el `id` desempata.
4. **Paginación** de 10 por página (`config/paginacion.py`): `?page=2`, `?page_size=25` (máximo 100).

```json
{"count": 16, "next": "http://127.0.0.1:8000/api/intentos-acceso/?page=2", "previous": null, "results": [ ... ]}
```

`GET /api/intentos-acceso/{id}/`: detalle (**403** si no es de su alcance).

---

## 9. Colección de Apidog y pruebas

Archivo: [`docs/apidog_smartconnect.json`](docs/apidog_smartconnect.json) (formato Postman v2.1, que Apidog importa directamente), con las carpetas **A a Q**. Las colecciones anteriores quedan en [`docs/apidog_smartconnect_entrega2.json`](docs/apidog_smartconnect_entrega2.json) (A a G) y [`docs/apidog_smartconnect_entrega1.json`](docs/apidog_smartconnect_entrega1.json), que ya no funciona sola porque todas las rutas piden token.

1. `python manage.py cargar_datos --reset` (deja los id siempre iguales), `python manage.py semillas` (necesario para las carpetas L y Q) y `python manage.py runserver`
2. En Apidog: **Import → Postman** → elegir el archivo.
3. Completar las **variables de la colección** (el archivo no trae contraseñas ni claves):

   | Variable | Local | AWS |
   |---|---|---|
   | `base_url` | `http://127.0.0.1:8000` (ya viene así) | `https://52-73-23-163.sslip.io` |
   | `clave_prueba` | `Hola132!` | la `CLAVE_PRUEBA` del `.env` del servidor |
   | `clave_lector_peatonal_norte`, `clave_lector_hall_a`, `clave_lector_puerta_casa7` (carpeta O) y `clave_lector_principal_d001`, `clave_lector_servicio_d001` (carpeta Q) | `lector-peatonal-norte-local`, `lector-hall-a-local`, `lector-puerta-casa7-local`, `lector-principal-d001-local`, `lector-servicio-d001-local` | `lector-<punto>-<CLAVE_LECTORES>` (la `CLAVE_LECTORES` del `.env` del servidor; también las muestran `cargar_datos` y `semillas`) |
   Al importar, Apidog suele quitar `{{base_url}}` de las rutas y lo pasa a la **Base URL del módulo**: en ese caso la URL se escribe en *Manage Environments → Base URL*, en la fila del módulo importado, y las claves van en *Variables* (en *Local Value*, que no se comparte).
4. Ejecutar cada carpeta **en orden**. La primera petición de cada carpeta es un login que guarda el token en `{{access}}`; las demás lo envían en `Authorization: Bearer`.

| Carpeta | Qué demuestra |
|---|---|
| A · Login y JWT | Login 200, clave incorrecta 401, renovar con el refresh, ruta con token 200, sin token 401, token inválido 401 |
| B · CRUD Terrenos | Listar, buscar, crear, detalle, PUT, PATCH, borrar y los rechazos (400 y 409) |
| C · CRUD Puntos de acceso | Igual que terrenos, con las reglas de edificio y vivienda |
| D · Asignar persona a vivienda | Caso válido guardado, 5 rechazos 400 que no cambian la base, 403 por falta de autoridad, revocar |
| E · Permisos 401 y 403 | Listados filtrados, 403 en detalle ajeno, 403 al crear o modificar sin permiso, 401 sin token |
| F · CRUD Personas · G · CRUD Viviendas | Las peticiones de la Entrega 1, ahora con token |
| H · Registro y aprobación | Registro sin token, rechazos, login pendiente 401, el administrador verifica y activa, desactivar y reactivar |
| I · Llaves y monitoreo | La propietaria entrega una llave, rechazos 400/403, la invitada entra y solo ve su vivienda, historial, revocar |
| J · Bloquear y permitir | Carlos bloquea a Ana: su mismo token pasa a 401, no puede renovarlo ni entrar; al permitirla vuelve |
| K · Intentos e historial | Residente autorizado (permitido), residente sin permiso (denegado), trabajador sin vivienda (permitido), 400/404/405, sin token 401, historial propio, administrador con filtros y 2 páginas |
| L · Semillas | Los escenarios de `semillas`: `residente.demo`, `trabajador.demo`, `sinpermiso.demo` y `admin.demo01` con más de 100 intentos en varias páginas |
| M · Cierre | `/api/info/` sin token, dos páginas, orden ascendente y descendente, desempate por id, atributo no permitido 400, objeto y ruta inexistentes 404, nombre corto 400 |
| N · Acceso móvil | Con permiso → permitido, sin permiso para esa puerta → denegado (ambos 201 y guardados), trabajador sin vivienda, fuera de rango, `medio` enviado por el cliente 400, sin token 401, acceso inexistente 404, historial `?medio=movil` |
| O · Lector UID y credenciales | Tarjeta activa → permitido, bloqueada → denegado, titular sin permiso → denegado, trabajador sin vivienda, UID desconocido sin persona, 401 sin clave / clave mala / JWT de otra persona, 400, registro persistido, UID único y credenciales |
| P · Invitaciones QR | Crear (contrato y 30 min), QR en PNG, duración impuesta 400, acceso ajeno 403, canje permitido, segundo canje denegado, registro persistido, puerta distinta no consume, código desconocido, revocar, ajuste sin permiso 403, ajuste a 60, duración inválida, ajustar una usada, predeterminado a 45, auditoría |
| Q · Semillas del cierre | UID permitido/denegado con los lectores de TR-D001, QR de ejemplo utilizado, revocado y **vencido**, `propietario.demo` invita, auditoría de TR-D002, historial por QR, operador |

Verificado: las 246 peticiones (y sus pruebas) pasan con las semillas cargadas; sin semillas pasan todas menos las carpetas L y Q. Para repetirla: `cargar_datos --reset` (y `semillas` si vas a correr L y Q). La colección no guarda tokens ni contraseñas: `access` y `refresh` quedan vacíos hasta hacer login, y `clave_prueba` y las claves de lectores se completan en Apidog.

**Correrla completa desde la terminal** (Node 18 o superior, sin instalar nada): `docs/correr_coleccion.js` ejecuta las peticiones con sus pruebas y muestra el resultado por carpeta. Pide la contraseña de las cuentas de prueba (o la toma de `SMARTCONNECT_CLAVE`).

```bash
node docs/correr_coleccion.js                                              # local
node docs/correr_coleccion.js --base https://52-73-23-163.sslip.io --sufijo-lectores <CLAVE_LECTORES>   # AWS
node docs/correr_coleccion.js --carpetas N,O,P                             # solo algunas carpetas
```

Antes de correrla entera, deja los datos limpios (`cargar_datos --reset` y `semillas`): la colección crea y modifica registros.

### Pruebas automáticas

```bash
python manage.py test        # 204 pruebas (1 se salta en SQLite: el canje simultáneo con hilos, que corre en MariaDB)
```

| Archivo | Qué prueba |
|---|---|
| `personas/tests.py` | CRUD de personas |
| `viviendas/tests.py` · `viviendas/tests_terrenos.py` | CRUD de viviendas y de terrenos |
| `accesos/tests.py` | CRUD de puntos de acceso |
| `accesos/tests_seguridad.py` | Login, refresh, 401, listados filtrados y 403 por alcance |
| `accesos/tests_asignaciones.py` | La operación: caso válido, rechazos, autoridad, revocación |
| `accesos/tests_registro_llaves.py` | Registro pendiente, verificar y activar, desactivar, llaves, bloqueo con token, historial por alcance |
| `accesos/tests_intentos.py` | La operación de intento (permitido, denegado, trabajador, motivos, 400/401/403/404/405) e historial (alcance, filtros, orden, 2 páginas) |
| `accesos/tests_semillas.py` | ~100 por tabla, repetir sin duplicar (también credenciales, lectores, invitaciones y auditoría), relaciones válidas, escenarios móvil/UID/QR, operador y administrador demo |
| `accesos/tests_movil.py` | Acceso móvil: las dos pruebas obligatorias con registro persistido, trabajador, cercanía simulada, 400/401/404/405, el cliente no elige `medio`, filtro `?medio=` |
| `accesos/tests_uid.py` | Lector UID (pruebas obligatorias, autenticación del lector, JWT no suplanta, contrato), credenciales (UID único, emitir y bloquear, permisos) y perfil operador |
| `accesos/tests_invitaciones.py` | Invitaciones: contrato, quién invita, el cliente no impone la duración, código y QR solo para solicitante y administrador, canje (permitido, reutilizado, desconocido, puerta distinta, vencida, revocada), carrera simulada, límite 429 (por IP real detrás de nginx y sin confiar en `X-Forwarded-For` en local), duración y auditoría; en MariaDB, 5 canjes simultáneos reales |
| `config/tests.py` | `/api/info/` pública, todos los listados paginados, dos páginas, orden asc/desc con desempate, 400 por atributo no permitido, 404 JSON de ruta y objeto (con `DEBUG=False`), nombres de al menos 3 caracteres |

## 10. Cierre: información, paginación, ordenamiento y errores

### Información del proyecto: `GET /api/info/`

Pública (sin token), responde **200** con un objeto (sin paginación):

```json
{
  "autor": ["Matías Cavieres Mora", "Matías Quiroz Nuñez"],
  "asignatura": "Programación Back End",
  "proyecto": "SmartConnect",
  "descripcion": "API REST para administrar terrenos residenciales, viviendas, personas y puntos de acceso, ...",
  "version": "1.0"
}
```

### Paginación (todos los listados)

`config/paginacion.py` · `DEFAULT_PAGINATION_CLASS` en `config/settings.py`. Todo `GET` de una colección responde:

```json
{"count": 113, "next": "https://.../api/personas/?page=2", "previous": null, "results": [ ... ]}
```

| Parámetro | Qué hace | Por defecto |
|---|---|---|
| `?page=N` | Número de página (una página que no existe responde 404) | 1 |
| `?page_size=N` | Registros por página | **10** (máximo 100) |

El detalle (`/api/<recurso>/{id}/`), `/api/info/` y las respuestas de las operaciones devuelven **un objeto**, sin paginación.

### Ordenamiento

`?ordering=<atributo>` ordena de menor a mayor; `?ordering=-<atributo>` de mayor a menor. Se pueden combinar con coma (`?ordering=tipo,-nombre`). Siempre se agrega el **id como desempate** (en la misma dirección que el primer atributo), así ninguna fila se repite ni se salta entre páginas. Un atributo no permitido responde **400** con la lista de los válidos (`config/orden.py`).

| Listado | Atributos para ordenar | Orden predeterminado |
|---|---|---|
| `/api/personas/` | `id`, `apellidos`, `nombres`, `rut`, `email`, `creado_en` | `id` |
| `/api/terrenos/` | `id`, `codigo`, `nombre`, `creado_en` | `id` |
| `/api/edificios/` | `id`, `nombre`, `pisos`, `terreno` | `id` |
| `/api/viviendas/` | `id`, `codigo`, `numero`, `tipo`, `terreno` | `id` |
| `/api/puntos-acceso/` | `id`, `nombre`, `tipo`, `terreno` | `id` |
| `/api/asignaciones/` · `/api/llaves/` | `id`, `fecha_inicio`, `fecha_fin`, `persona`, `vivienda` | `id` |
| `/api/intentos-acceso/` | `fecha`, `id`, `resultado`, `acceso` | `-fecha` (más reciente primero) |
| `/api/credenciales/` | `id`, `uid`, `estado`, `fecha_emision` | `id` |
| `/api/invitaciones/` | `id`, `emitida_en`, `vence_en`, `nombre_invitado` | `-emitida_en` (más reciente primero) |
| `/api/ajustes-duracion/` | `id`, `fecha_hora` | `-fecha_hora` (más reciente primero) |

Ejemplos: `/api/terrenos/?ordering=nombre`, `/api/terrenos/?ordering=-nombre`, `/api/intentos-acceso/?ordering=fecha&page=2`.

**Orden de aplicación**: primero los permisos (cada `get_queryset` limita al alcance del usuario), después los filtros, después el orden y al final la paginación. Así un filtro u orden nunca muestra registros ajenos.

### Filtros elegidos

| Listado | Filtros | Para qué |
|---|---|---|
| Personas | `?buscar=` (nombre, apellido, RUT o email), `?activo=true\|false` | Encontrar a alguien y ver los registros pendientes de aprobación |
| Terrenos | `?buscar=`, `?administrador=<id>`, `?activo=` | Ver los terrenos de un administrador |
| Viviendas | `?tipo=casa\|departamento`, `?terreno=<id>` | Separar casas de departamentos por terreno |
| Puntos de acceso | `?terreno=`, `?tipo=`, `?ambito=terreno\|edificio\|vivienda`, `?buscar=` | Distinguir entradas comunes, halls y puertas privadas |
| Asignaciones | `?vivienda=`, `?persona=`, `?rol=`, `?activa=` | Revisar quién vive dónde y con qué rol |
| Historial | `?persona=`, `?acceso=`, `?terreno=`, `?resultado=`, `?medio=`, `?desde=AAAA-MM-DD`, `?hasta=AAAA-MM-DD` | Auditar intentos por persona, puerta, resultado y fechas (un valor mal escrito responde 400) |
| Credenciales | `?persona=`, `?estado=activa\|bloqueada\|perdida`, `?uid=` | Encontrar una tarjeta o las bloqueadas |
| Invitaciones | `?estado=vigente\|utilizada\|revocada\|vencida`, `?acceso=` | Ver qué invitaciones siguen sirviendo |
| Ajustes de duración | `?terreno=`, `?invitacion=` | Auditar los cambios de un terreno o de una invitación |

### Errores en JSON

Dentro de la API, DRF responde los errores en JSON. Para lo demás (rutas que no existen) `config/errores.py` define `handler404`, `handler400`, `handler403` y `handler500`, que con `DEBUG=False` también responden JSON:

| Código | Cuándo | Ejemplo |
|---|---|---|
| 400 | Datos inválidos | `{"nombre": ["Debe tener al menos 3 caracteres."]}` |
| 401 | Sin token o token inválido | `{"detail": "Las credenciales de autenticación no se proveyeron."}` |
| 403 | Autenticado pero sin permiso | `{"detail": "No tienes permiso para realizar esta acción sobre este recurso."}` |
| 404 objeto | `/api/terrenos/99999/` | `{"detail": "No encontrado."}` |
| 404 ruta | `/api/no-existe/` (con `DEBUG=False`) | `{"detail": "La ruta /api/no-existe/ no existe."}` |

### Validaciones de nombres

Nombres de personas (`nombres`, `apellidos`), terrenos, edificios, puntos de acceso y roles: **al menos 3 caracteres** sin contar espacios. Se valida en el modelo (`MinLengthValidator`, así también lo cumplen las semillas con `full_clean()`) y en los serializers (`texto_obligatorio`).

## 11. Medios de acceso y acceso móvil

Cada intento guarda el **medio** con que se pidió: `uid` (tarjeta o llavero RFID leído por un lector), `movil` (la app con JWT) o `qr` (invitación). El medio lo pone el **servidor según la ruta** que se usó; si el cliente manda `medio`, `persona`, `resultado`, `motivo`, `fecha`, `credencial` o `uid_recibido`, responde **400** *"Lo decide el servidor: no se envía."*. Los intentos guardados antes del cierre (`rfid`, `app`) se convirtieron con la migración `accesos/0004_medio_uid_movil_qr` (`rfid` → `uid`, `app` → `movil`).

### `POST /api/accesos/movil/` (requiere JWT)

```http
POST /api/accesos/movil/
Authorization: Bearer <access>

{"acceso": 12}
```

Opcionales: `"sentido": "entrada" | "salida"` y `"distancia_m": 12.5`.

- **Identidad**: la persona sale del token (`request.user` → `Persona.usuario`), nunca del body.
- **Permiso**: misma regla de `accesos/decision.py` (punto habilitado y autorización vigente que incluya ese punto).
- **Cercanía simulada**: no hay GPS ni Bluetooth; la app informa `distancia_m`. Si es mayor a **50 m** (`RANGO_CERCANIA_M`) el intento queda **denegado** con *"Fuera del rango de cercanía"*. Sin `distancia_m` se asume que la persona está frente al acceso.
- Responde **201** con el intento guardado (permitido o denegado), **401** sin token, **400** con un body inválido, **403** si la cuenta no tiene una persona activa, **404** si el acceso no existe y **405** con GET.

| Prueba | Cuenta | Acceso | Resultado |
|---|---|---|---|
| Móvil permitido | `ema` | Puerta Casa 7 | 201 · `permitido` · *Autorización vigente: residente* |
| Móvil denegado | `ema` | Portón Principal (de su terreno, pero no lo tiene) | 201 · `denegado` · *Punto de acceso no autorizado* |
| Trabajador sin vivienda | `sofi` | Hall Torre A | 201 · `permitido` · rol trabajador, sin vivienda |

`POST /api/intentos-acceso/` (de la entrega anterior) sigue funcionando y hace exactamente lo mismo.

## 12. Lector UID, credenciales RFID y perfil operador

### El lector se autentica con su propia clave

El lector de tarjetas se **simula** desde Apidog. Cada lector es un `Dispositivo` (`accesos/models.py`) instalado en **un** punto de acceso y tiene su propia clave. En la base solo se guarda el **hash SHA-256** de la clave.

```bash
python manage.py crear_lector --acceso 1 --nombre "Lector Peatonal Norte"   # muestra la clave UNA vez
python manage.py crear_lector --rotar 1                                      # clave nueva (la anterior deja de servir)
```

`cargar_datos` crea 4 lectores de prueba con clave `lector-<punto>-local` (en un servidor público se cambia el sufijo con `CLAVE_LECTORES` en el `.env`):

| Lector | Acceso | Clave local |
|---|---|---|
| Lector Peatonal Norte | Peatonal Norte (Los Robles) | `lector-peatonal-norte-local` |
| Lector Hall Torre A | Hall Torre A (Los Robles) | `lector-hall-a-local` |
| Lector Portón Principal | Portón Principal (El Bosque) | `lector-porton-bosque-local` |
| Lector Puerta Casa 7 | Puerta Casa 7 (El Bosque) | `lector-puerta-casa7-local` |

### `POST /api/accesos/uid/`

```http
POST /api/accesos/uid/
Authorization: Lector lector-peatonal-norte-local

{"uid": "04A1B2C3D4"}
```

- **Autenticación** (`accesos/autenticacion.py`): solo `Authorization: Lector <clave>`. Sin clave, con clave mala o con el lector desactivado → **401**. Un **JWT de una persona no sirve** en esta ruta (401): así nadie puede enviar el UID de otro titular para entrar por él. A la vez, la clave del lector no sirve en el resto de la API.
- **El acceso es el del lector**: no hace falta enviarlo; si se envía otro → **400**.
- **Decisión** (`decidir_acceso_uid` en `accesos/decision.py`): UID desconocido → denegado *Credencial desconocida* (se guarda el UID, sin persona) · credencial bloqueada o perdida → denegado · titular desactivado → denegado · después la regla de siempre (autorización vigente que incluya ese punto).
- Responde **201** con el intento guardado (`medio = uid`, persona, credencial y UID recibido). UID que no es hexadecimal → **400**.

| Prueba | Lector | UID | Resultado |
|---|---|---|---|
| UID permitido | Peatonal Norte | `04A1B2C3D4` (Ana, activa) | 201 · `permitido` |
| UID denegado (bloqueada) | Peatonal Norte | `04A7B8C9D0` (Lucas, bloqueada) | 201 · `denegado` · *Credencial bloqueada* |
| UID denegado (sin permiso) | Puerta Casa 7 | `04C1D2E3F4` (Sofi, trabaja en otro terreno) | 201 · `denegado` · *Sin autorización en este terreno* |
| Trabajador sin vivienda | Hall Torre A | `04C1D2E3F4` (Sofi) | 201 · `permitido` · rol trabajador |

### Credenciales RFID: `/api/credenciales/`

`GET` lista y detalle, `POST` emitir, `PUT`/`PATCH` cambiar `estado` (`activa`, `bloqueada`, `perdida`) o `tipo`. **Sin DELETE** (405): una credencial con historial se bloquea, no se borra. El **UID es único** (se guarda en mayúsculas; repetido → 400) y no se reasigna a otra persona.

Emite y bloquea el administrador del terreno donde el titular tiene un vínculo (o el personal). El titular y el operador solo consultan. Filtros `?persona=`, `?estado=`, `?uid=`; orden `?ordering=id|uid|estado|fecha_emision`.

### Perfil operador

Rol `operador` (ámbito terreno), asignado con una autorización del terreno. **Consulta** los maestros de ese terreno (personas, viviendas, edificios, puntos de acceso, credenciales), pero **no crea ni modifica nada** (403) y no ve otros terrenos. Las operaciones de ingreso se siguen decidiendo con las reglas del dominio. Se define en `config/permisos.py` (`ids_terrenos_operados`, `ids_terrenos_consulta`).

## 13. Invitaciones QR

El propietario administrador invita a un amigo **sin cuenta** por un acceso que él tiene. La API guarda **solicitante** (persona con cuenta) e **invitado** (solo el nombre) por separado. El código es aleatorio (64 caracteres hexadecimales), sirve **una sola vez** y vence según la duración del terreno.

### Crear: `POST /api/invitaciones/` (JWT)

```json
{"nombre_invitado": "Camila Soto", "acceso": 1}
```

Respuesta **201**:

```json
{"id": 42, "nombre_invitado": "Camila Soto", "acceso": 1, "duracion_minutos": 30,
 "vence_en": "2026-12-05T12:30:00-03:00", "link_qr": "https://.../api/invitaciones/42/qr/", "codigo_qr": "9f2c…(64)"}
```

- **Quién invita** (`puede_invitar` en `accesos/invitaciones.py`): el administrador del terreno, o un propietario administrador **vigente que tenga ese acceso**. Propietarios normales, arrendatarios, residentes, trabajadores e invitados → **403**.
- **La duración la pone el servidor**: la del terreno (`Terreno.duracion_invitacion_minutos`, 30 por defecto). Si el cliente manda `duracion_minutos`, `vence_en`, `codigo_qr` o `estado` → **400**. `vence_en = emitida_en + duración`.
- **El código solo lo ven** el solicitante, el administrador del terreno y el personal (`GET /api/invitaciones/{id}/` y `GET /api/invitaciones/{id}/qr/`). Conocer el id no da acceso (**403**). Compartir el QR con el invitado lo hace el solicitante.
- `GET /api/invitaciones/{id}/qr/` devuelve un **PNG** con el mismo `codigo_qr` dentro (librerías `qrcode` + `pypng`, en Python puro).
- Listado `GET /api/invitaciones/`: paginado, `?estado=vigente|utilizada|revocada|vencida`, `?acceso=`, `?ordering=emitida_en|vence_en|id|nombre_invitado` (por defecto, la más reciente primero).

### Canje público: `POST /api/accesos/invitacion/` (SIN JWT)

```json
{"codigo_qr": "9f2c…", "acceso": 1}
```

Revisa en este orden (`motivo_de_rechazo`): código desconocido → acceso distinto → revocada → ya utilizada → vencida → acceso deshabilitado → el solicitante ya no tiene ese acceso. **Nada de eso consume la invitación**: una puerta equivocada no gasta el único ingreso. Responde **201** con el intento:

```json
{"intento_id": 85, "resultado": "permitido", "motivo": "Invitación vigente",
 "persona": {"nombre": "Camila Soto", "tipo": "invitado"},
 "invitado_por": {"nombre": "Ana Rojas Pinto", "como": "propietario administrador de LR-A-101"},
 "acceso": {"id": 1, "nombre": "Peatonal Norte"},
 "invitacion": {"id": 4, "emitida_en": "…", "vence_en": "…", "usada_en": "…", "duracion_minutos": 60,
                "ultimo_ajuste": {"por": "Carlos Muñoz Herrera", "fecha": "…", "anterior_minutos": 30, "nuevo_minutos": 60}},
 "invitacion_estado": "utilizada"}
```

Si se permite, la respuesta es lo que vería el guardia o la pantalla de la puerta: **quién es** el invitado, **quién lo invitó y desde dónde** (su vivienda, o "administrador del terreno …"), la vigencia y **el último ajuste de duración con quién lo hizo** (`ultimo_ajuste` es `null` si nadie la cambió). En un rechazo solo vienen `intento_id`, `resultado`, `motivo` y `acceso`, **sin datos personales**. Un código desconocido también queda como intento denegado, sin persona. En el historial se guarda la **invitación** (con su solicitante e invitado), pero **nunca el código**. Cuerpo inválido → **400**; acceso inexistente → **404**; más de 30 canjes por minuto desde la misma IP → **429** (`LIMITE_CANJE_QR` en el `.env`).

**Un solo uso, aunque lleguen dos canjes juntos** (`canjear` en `accesos/invitaciones.py`): dentro de `transaction.atomic()` se hace un **UPDATE condicional** `WHERE estado='vigente' AND vence_en > ahora`. La base de datos garantiza que solo una petición actualiza la fila; la otra actualiza 0 filas y queda *Invitación ya utilizada*. El consumo y el intento se guardan en la misma transacción. Para probarlo: `python docs/prueba_canje_simultaneo.py --base http://127.0.0.1:8000 --usuario ana --acceso 1` (lanza 5 canjes a la vez; debe salir 1 permitido).

### Revocar: `POST /api/invitaciones/{id}/revocar/`

El solicitante de su propia invitación o el administrador del terreno. Solo una vigente; una utilizada, vencida o ya revocada → **400** (no se reactivan).

### Duración

| Qué | Endpoint | Quién | Efecto |
|---|---|---|---|
| Predeterminada del terreno | `POST /api/terrenos/{id}/duracion-invitaciones/` `{"duracion_minutos": 45}` | Administrador del terreno (o personal) | Solo las invitaciones **nuevas** |
| Una invitación vigente | `PATCH /api/invitaciones/{id}/duracion/` `{"duracion_minutos": 60}` | Administrador del terreno (o personal) | Recalcula `vence_en` **desde la misma emisión**; el QR original usa el nuevo vencimiento |

- Límites: número entero de **1 a 1440 minutos** (24 horas). Fuera de eso, `0`, negativos o texto → **400**.
- El solicitante no ajusta la duración (**403**). Una invitación utilizada, revocada o vencida no se ajusta (**400**).
- **Auditoría** (`AjusteDuracion`): cada cambio guarda quién (cuenta), cuándo, el terreno, la invitación (si aplica) y los minutos anterior y nuevo. Se consulta en `GET /api/ajustes-duracion/` (administrador del terreno y personal).
- `duracion_invitacion_minutos` aparece en `GET /api/terrenos/`, pero no se cambia con `PATCH /api/terrenos/{id}/` (para que siempre quede auditado).

---

## 14. Despliegue en AWS

**URL base de la API en AWS:** `https://52-73-23-163.sslip.io` (ej. `GET https://52-73-23-163.sslip.io/api/info/`).

EC2 con **Amazon Linux 2023** e IP elástica → **nginx** con HTTPS (Let's Encrypt, dominio gratuito `sslip.io`) → **gunicorn** (servicio systemd) → Django → **MariaDB 10.11** en la misma instancia (el puerto 3306 no se abre). Paso a paso en [`docs/despliegue_aws.md`](docs/despliegue_aws.md); archivos en [`despliegue/`](despliegue/):

| Archivo | Para qué |
|---|---|
| `despliegue/smartconnect.service` | gunicorn como servicio (arranca solo y se reinicia si falla) |
| `despliegue/nginx_smartconnect.conf` | nginx delante de gunicorn; `certbot --nginx` le agrega HTTPS |
| `requirements-aws.txt` | dependencias + `gunicorn` y `mysqlclient` |
| `.env` (desde `.env.example`) | secretos y configuración del servidor; **no** se sube a GitHub |

Variables que cambian en el servidor: `DEBUG=False`, `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` con el dominio, `DB_ENGINE=mysql` y los datos de la base, `NUM_PROXIES=1` (el límite de canjes QR usa la IP real que agrega nginx), `HTTPS=True` (redirección a https y HSTS), y `CLAVE_PRUEBA` / `CLAVE_LECTORES` para que las cuentas de prueba y los lectores del servidor no usen las claves conocidas del repositorio. Con MariaDB, `python manage.py createcachetable` crea la tabla del contador del límite, compartida por todos los procesos de gunicorn. `python manage.py check --deploy` termina sin problemas con esa configuración.

### Informe y evidencias

- Informe técnico: [`docs/informe/informe_smartconnect.pdf`](docs/informe/informe_smartconnect.pdf) (fuente: `informe_smartconnect.md`).
- Evidencias: `python docs/informe/capturar_evidencias.py --base https://<dominio> --sufijo-lectores <CLAVE_LECTORES>` ejecuta contra la URL indicada las seis pruebas del negocio, los casos de invitaciones, el historial, la paginación y los errores, y escribe `docs/informe/evidencias_aws.md`. En ese archivo, las contraseñas, los tokens, las claves de lector y los códigos QR quedan como «oculto». Al terminar, el script revoca las invitaciones que hayan quedado vigentes.
- PDF: `pip install markdown weasyprint` y luego `python docs/informe/generar_informe.py`.
