<div class="portada">
<hr class="regla">
<p class="titulo">SMARTCONNECT – API DE CONTROL DE ACCESO</p>
<p class="subtitulo">Informe técnico · Terrenos y conjuntos residenciales</p>
<hr class="regla">
<div class="datos">
<p><b>NOMBRE:</b> Matías Cavieres Mora y Matías Quiroz Nuñez</p>
<p><b>CARRERA:</b> Ingeniería en Informática</p>
<p><b>ASIGNATURA:</b> Programación Back End</p>
<p><b>SECCIÓN:</b> P2-C1</p>
<p><b>PROFESOR:</b> Javier Eduardo Ahumada Cortés</p>
<p><b>FECHA:</b> Martes 15 de diciembre de 2026</p>
</div>
</div>

# 1. Portada e identificación

Este informe muestra cómo quedó SmartConnect en su versión final: una API RESTful hecha en Django REST Framework que administra terrenos residenciales y controla el ingreso por tarjeta (UID), por celular y por invitación QR, publicada en AWS con HTTPS. Los datos de identificación están en la portada. La misma API los entrega en `GET /api/info/`, una ruta pública que no necesita token (evidencia [[ev:info]] del Anexo B).

Tabla: Identificación de la entrega

| Dato | Valor |
|---|---|
| Repositorio | https://github.com/yuudhar/smartconnect |
| Commit entregado | `1b22eb7` |
| API en AWS | https://52-73-23-163.sslip.io |

[[INDICE]]

# 2. Contexto, problema y objetivo

## 2.1 Problema

Un terreno o conjunto residencial tiene casas, departamentos y varios puntos por donde se entra: portones vehiculares, puertas peatonales, halls de edificio y la puerta de cada vivienda. La administración necesita saber quién puede entrar, por dónde, con qué credencial y qué pasó en cada intento, y además conservar un historial que sirva de respaldo.

Lo que complica el problema es que las personas no tienen un solo papel. Una misma persona puede ser arrendataria en un departamento y propietaria de una casa en otro terreno; hay trabajadores que entran sin tener vivienda y visitas que no tienen cuenta. Por eso no basta con una lista de usuarios con un rol fijo: el permiso depende del lugar y del acceso.

## 2.2 Objetivos

Nuestro objetivo general fue construir y dejar funcionando en AWS una API que administre los recursos de SmartConnect, aplique JWT y permisos según el terreno, la vivienda y el acceso de cada persona, y registre cada intento de ingreso por UID, móvil o QR, respondiendo JSON que se pueda verificar desde afuera.

Para lograrlo nos propusimos los siguientes objetivos específicos.

- Mantener cuatro maestros con CRUD completo: personas, terrenos, viviendas y puntos de acceso.
- Asignar personas a viviendas comprobando que quien asigna tenga autoridad y sin permitir duplicados.
- Decidir en el servidor, y no en el cliente, si una persona puede pasar, y guardar siempre el intento.
- Emitir invitaciones QR temporales de un solo uso para visitas sin cuenta, con duración configurable y auditada.
- Entregar un historial paginado, ordenable y filtrable, donde cada uno vea solo lo que le corresponde.
- Dejar datos de prueba reproducibles y una colección de Apidog que pruebe todas las rutas.

## 2.3 Usuarios

En la Tabla 2 se ven los perfiles que usan el sistema. Los dos últimos no son personas con cuenta: el invitado entra solo con su código y el lector es un dispositivo con su propia clave.

Tabla: Perfiles de usuario de SmartConnect

| Perfil | Qué hace en SmartConnect |
|---|---|
| Personal de SmartConnect | Administra todo el sistema |
| Administrador del terreno | Gestiona las viviendas, los puntos de acceso, las credenciales y las personas de sus terrenos; aprueba registros y configura la duración de las invitaciones |
| Propietario administrador | Incorpora personas a su vivienda (arrendatarios, residentes, llaves) e invita amigos por QR a los accesos que él mismo tiene |
| Propietario, arrendatario, residente | Ingresan y consultan su propio historial |
| Trabajador | Ingresa por los puntos de su terreno que tiene permitidos, sin tener vivienda |
| Operador | Atiende la caseta: consulta los maestros de su terreno, sin modificarlos |
| Invitado QR | Amigo sin cuenta que entra una sola vez con el código de su invitación |
| Lector UID | Dispositivo simulado que lee tarjetas o llaveros RFID y consulta la API con su propia clave |

## 2.4 Funcionalidades y alcance

La versión final cubre el recorrido completo. El personal o el administrador crea el terreno, sus viviendas y sus accesos; las personas se registran y el administrador las aprueba; el propietario administrador incorpora a su familia o arrendatarios y les da accesos; y cada ingreso, por cualquiera de los tres medios, queda registrado con su resultado y su motivo.

Además del CRUD de los cuatro maestros, la API tiene asignaciones con control de autoridad, registro con aprobación, llaves del propietario, credenciales RFID, intentos de acceso por los tres medios, historial con paginación, orden y filtros, invitaciones QR con auditoría de su duración y semillas que se pueden cargar las veces que se quiera sin duplicar datos.

> **La apertura de puertas y portones es simulada.** Que un intento quede `permitido` significa que la API autoriza el ingreso, no que se haya abierto una puerta física. El lector UID, la cercanía del celular y el lector QR también son simulados: no se usa hardware ni aplicación móvil, y Apidog cumple el papel del lector y del celular.

# 3. Arquitectura y organización

## 3.1 Aplicaciones de Django

Separamos el proyecto en cuatro aplicaciones de Django según el tema de cada una. En la Tabla 3 se ve qué hace cada una.

Tabla: Aplicaciones de Django y su responsabilidad

| Aplicación | Responsabilidad |
|---|---|
| `config` | Configuración (`settings.py` y lectura del `.env`), rutas (`urls.py`), políticas de permisos (`permisos.py`), paginación, orden con desempate, errores JSON (`errores.py`) y `GET /api/info/` |
| `personas` | Personas, registro con aprobación, activar y desactivar, y credenciales RFID |
| `viviendas` | Terrenos (con la duración predeterminada de las invitaciones), edificios y viviendas |
| `accesos` | Roles, puntos de acceso, autorizaciones (asignaciones y llaves), intentos de acceso por los tres medios, lectores UID, invitaciones QR, auditoría de duración y los comandos `cargar_datos`, `semillas` y `crear_lector` |

## 3.2 Diagrama de arquitectura

En la Figura 1 se ve cómo se conectan las piezas. Cada solicitud entra por las rutas de `config/urls.py` y pasa a una vista o ViewSet, que valida los datos con un serializer y revisa los permisos con la política del recurso. La decisión de acceso está en funciones aparte (`accesos/decision.py` y `accesos/invitaciones.py`), y los modelos guardan el resultado en la base de datos. Los números de la figura corresponden a los pasos de la sección 3.3.

Figura: Arquitectura y recorrido de una solicitud

![Arquitectura y recorrido de una solicitud](arquitectura.svg)

## 3.3 Recorrido de una solicitud de acceso

Tomamos como ejemplo un intento por UID, que es el que pasa por más pasos.

1. El lector envía `POST /api/accesos/uid/` con `{"uid": "04A1B2C3D4"}` y el encabezado `Authorization: Lector <clave>`.
2. `config/urls.py` dirige la petición a `AccesoUidView`.
3. `LectorAuthentication` calcula el SHA-256 de la clave y busca un `Dispositivo` activo con ese hash. Si no lo encuentra responde **401**. El acceso donde ocurre el intento es el del lector.
4. El permiso `EsLector` solo admite lectores. Un JWT de una persona responde **401**: así nadie puede hacerse pasar por otro titular enviando su UID.
5. `LecturaUidSerializer` valida el UID (hexadecimal, de 4 a 32 caracteres) y lo pasa a mayúsculas. Si el cuerpo es inválido responde **400** y no se crea ningún intento.
6. `decidir_acceso_uid` busca la credencial y revisa su estado y el de su titular. Después `decidir_acceso` busca una autorización vigente que incluya ese punto, y el resultado queda `permitido` o `denegado` con su motivo.
7. y 8. Se guarda un `RegistroAcceso` con la fecha y hora del servidor, el acceso, `medio = uid`, la persona, el UID recibido, la autorización usada, el resultado y el motivo.
9. La API responde **201** con el intento guardado (`id`, acceso, fecha, `resultado`, `motivo`, `medio`, persona y UID recibido).

Los otros dos medios siguen el mismo camino con dos diferencias. En el **móvil** la persona sale del JWT (`request.user`) y el cliente solo dice el acceso. En el **QR** la ruta es pública y `accesos/invitaciones.canjear` consume la invitación y guarda el intento en la misma transacción; su respuesta trae `intento_id`, `resultado`, `motivo` y `acceso`, más los datos del invitado si se permite.

# 4. Modelo de base de datos

## 4.1 Diagrama entidad-relación

La Figura 2 muestra el diagrama entidad-relación de la versión final. Lo generamos con `docs/generar_diagrama_er.py`, que antes de dibujar compara cada tabla con los modelos de Django y se detiene si falta o sobra una columna; así el diagrama no puede quedar desactualizado respecto de la base. La versión en alta resolución está en `docs/diagrama_er_v7.png` y en `docs/diagrama_er_v7.svg`, que se puede ampliar sin perder calidad.

Figura: Diagrama entidad-relación v7

![Diagrama entidad-relación v7](../diagrama_er_v7.png)

## 4.2 Modelo físico

El modelo físico está en `docs/modelo_fisico.md` y lo genera `docs/generar_modelo_fisico.py` desde los mismos modelos. Para cada tabla indica las columnas, el tipo en MariaDB, si acepta nulos, las claves primarias y foráneas, los valores únicos y las restricciones CHECK. El esquema SQL que crean las migraciones está en `docs/esquema_inicial.sql`.

## 4.3 Entidades y relaciones

La idea central del modelo es que el rol no es un campo de la persona, sino de su vínculo con un lugar. Por eso la relación entre personas y viviendas pasa por **Autorizacion** (persona, terreno, vivienda si corresponde, rol y fechas), y cada autorización dice qué accesos abre por medio de **AutorizacionPunto**. Así la misma persona puede ser arrendataria en un terreno y propietaria en otro. En la Tabla 4 se resumen las entidades.

Tabla: Entidades principales y sus relaciones

| Entidad | Qué representa | Relaciones principales |
|---|---|---|
| Terreno | Conjunto residencial, su administrador y la duración predeterminada de las invitaciones (30 min, entre 1 y 1440) | Persona (administrador) 1 : 0..N Terreno |
| Edificio / Vivienda | Torres; casas y departamentos | Terreno 1 : 0..N Vivienda · Edificio 0..1 : 0..N Vivienda (CHECK: casa sin edificio, departamento con edificio) |
| Persona / Cuenta | Datos de la persona y su login (`auth_user`) | Persona 0..1 : 0..1 Cuenta |
| Rol | Participación según el lugar: `propietario_admin`, `propietario`, `arrendatario`, `residente`, `invitado` (de vivienda) y `trabajador`, `operador` (de terreno) | Rol 1 : 0..N Autorizacion |
| Autorizacion | Vínculo de una persona con un terreno y, si corresponde, con una vivienda; vigencia y quién la otorgó | Persona 1 : 0..N · Terreno 1 : 0..N · Vivienda 0..1 : 0..N |
| AutorizacionPunto | Accesos que permite cada autorización | Autorizacion N : M PuntoAcceso (UNIQUE del par) |
| PuntoAcceso | Puerta, portón o acceso del terreno, de un edificio o de una vivienda | Terreno 1 : 0..N (CHECK: edificio o vivienda, no ambos) |
| Credencial | Tarjeta o llavero RFID: UID único y estado (activa, bloqueada, perdida) | Persona 1 : 0..N Credencial |
| Dispositivo | Lector UID simulado, con su clave guardada como hash | PuntoAcceso 1 : 0..N Dispositivo |
| Invitacion | QR de un solo uso: solicitante, invitado sin cuenta, acceso, código, emisión, duración, vencimiento y estado | Persona 1 : 0..N · PuntoAcceso 1 : 0..N (CHECK `vence_en > emitida_en`) |
| AjusteDuracion | Auditoría: quién cambió la duración, cuándo, y los minutos anterior y nuevo | Cuenta 1 : 0..N · Terreno 1 : 0..N · Invitacion 0..1 : 0..N |
| RegistroAcceso | Cada intento: fecha del servidor, acceso, medio, resultado, motivo y la identidad que corresponda | PuntoAcceso 1 : 0..N · Persona, Credencial, Autorizacion e Invitacion 0..1 : 0..N |

El invitado QR no es una Persona: no tiene cuenta ni datos personales, solo un nombre. Por eso la invitación guarda por separado al **solicitante** (una Persona) y al **invitado** (`nombre_invitado`). El JWT tampoco aparece en el diagrama, porque no se guarda en la base: es un texto firmado que el servidor verifica sin consultar ninguna tabla.

## 4.4 Restricciones

Dejamos que la base de datos también cuide las reglas importantes, para que no dependan solo de la API.

- Claves foráneas con `PROTECT`: no se puede borrar una persona, un terreno o un acceso que tenga historial. La API responde **409** con la lista de lo relacionado, y para dar de baja algo se desactiva.
- Valores únicos: RUT, email, UID de la credencial, código de terreno y de vivienda, código de la invitación y el par autorización–punto.
- Restricciones CHECK: casa sin edificio y departamento con edificio; un punto es de un edificio o de una vivienda, no de ambos; `fecha_fin ≥ fecha_inicio` en la autorización; `vence_en > emitida_en` en la invitación.

# 5. Endpoints de la API

Todas las rutas empiezan con `/api/`. Salvo que se indique otra cosa, piden `Authorization: Bearer <access>`. Las colecciones vienen paginadas y se pueden ordenar (sección 8). Los números de evidencia remiten al Anexo B, que trae las solicitudes y respuestas reales.

## 5.1 Códigos de respuesta

En la Tabla 5 están los códigos que usa la API y qué significa cada uno.

Tabla: Códigos HTTP que devuelve la API

| Código | Significado |
|---|---|
| 200 / 201 / 204 | Consulta, creación o eliminación correcta |
| 400 | Datos inválidos |
| 401 | Sin token, token inválido o cuenta desactivada |
| 403 | La acción está fuera del alcance del usuario |
| 404 | El objeto o la ruta no existe |
| 405 | El método no está permitido (por ejemplo, modificar el historial) |
| 409 | No se puede borrar porque tiene registros relacionados |
| 429 | Demasiados canjes de QR desde la misma IP |

## 5.2 Rutas

La Tabla 6 documenta cada ruta: método y URL, qué hace, quién la puede usar, qué datos recibe y qué códigos devuelve.

Tabla: Endpoints de SmartConnect

| Método y URL | Operación | Quién | Datos | Códigos |
|---|---|---|---|---|
| `GET info/` | Información del proyecto | Público | — | 200 (ev. [[ev:info]]) |
| `POST token/` | Obtener access y refresh | Público | `username`, `password` | 200, 401 (ev. [[ev:login]]) |
| `POST token/refresh/` | Renovar el access | Público | `refresh` | 200, 401 (ev. [[ev:refresh]]) |
| `POST registro/` | Crear una cuenta pendiente de aprobación | Público | datos de la persona + `vivienda`, `rol` | 201, 400 (ev. [[ev:registro]]) |
| `GET/POST personas/` · `GET/PUT/PATCH/DELETE personas/{id}/` | CRUD de personas | Personal y administradores (según alcance); cada persona ve y edita sus datos | `rut`, `nombres`, `apellidos`, `email`, `telefono`; filtros `buscar`, `activo` | 200, 201, 204, 400, 403, 404, 409 (ev. [[ev:maestro_personas]], [[ev:verificar]]) |
| `POST personas/{id}/activar/` · `desactivar/` | Aprobar o bloquear a una persona | Administrador de su terreno, personal | — | 200, 403 (ev. [[ev:activar]]) |
| `GET/POST terrenos/` · `GET/PUT/PATCH/DELETE terrenos/{id}/` | CRUD de terrenos | Ver: quien tiene vínculo · crear y borrar: personal · modificar: personal o administrador | `codigo`, `nombre`, `direccion`, `administrador`, coordenadas | 200, 201, 204, 400, 403, 404, 409 (ev. [[ev:orden_asc]], [[ev:orden_desc]], [[ev:nombre_corto]], [[ev:403]], [[ev:404_objeto]]) |
| `POST/PATCH terrenos/{id}/duracion-invitaciones/` | Cambiar la duración predeterminada (auditada) | Administrador del terreno, personal | `duracion_minutos` 1..1440 | 200, 400, 403 (ev. [[ev:predeterminada]]) |
| `GET edificios/` · `edificios/{id}/` | Consultar edificios | Quien tiene vínculo con el terreno | — | 200, 404 (ev. [[ev:edificios]]) |
| `GET/POST viviendas/` · `GET/PUT/PATCH/DELETE viviendas/{id}/` | CRUD de viviendas | Administrador del terreno, personal | `codigo`, `tipo`, `numero`, `terreno`, `edificio` | 200, 201, 204, 400, 403, 404, 409 (ev. [[ev:maestro_viviendas]]) |
| `GET/POST puntos-acceso/` · `GET/PUT/PATCH/DELETE puntos-acceso/{id}/` | CRUD de puntos de acceso | Administrador del terreno, personal; el operador solo consulta | `nombre`, `tipo`, `terreno`, `edificio` o `vivienda` | 200, 201, 204, 400, 403, 404, 409 (CRUD completo: ev. [[ev:crud_crear]]–[[ev:crud_404]]) |
| `GET/POST asignaciones/` · `GET asignaciones/{id}/` · `POST asignaciones/{id}/revocar/` | Asignar una persona a una vivienda | Propietario administrador de esa vivienda, personal (el administrador del terreno recibe **403**) | `persona`, `vivienda`, `rol`, `puntos`, fechas | 201, 400, 403 (ev. [[ev:asignar]]–[[ev:asignar_revocar]]) |
| `GET/POST llaves/` · `GET llaves/{id}/` | Llave del propietario administrador (cuenta nueva con rol invitado) | Propietario administrador | datos de la persona + `vivienda`, `puntos` | 201, 400, 403 (ev. [[ev:llave]]) |
| `GET/POST credenciales/` · `GET/PUT/PATCH credenciales/{id}/` | Credenciales RFID (sin DELETE: se bloquean) | Administrador del terreno, personal; el titular y el operador consultan | `uid` (único), `persona`, `tipo`, `estado` | 200, 201, 400, 403 (ev. [[ev:uid_repetido]]) |
| `POST accesos/uid/` | Intento por UID | Lector (`Authorization: Lector <clave>`) | `uid`, `acceso` (opcional), `sentido` | 201, 400, 401 (ev. [[ev:uid_ok]]–[[ev:uid_sin_permiso]], [[ev:trab_uid]], [[ev:lector_401]]–[[ev:uid_400]]) |
| `POST accesos/movil/` | Intento móvil | JWT de la persona | `acceso`, `distancia_m` (opcional) | 201, 400, 401, 404 (ev. [[ev:movil_ok]], [[ev:movil_no]], [[ev:trab_movil]], [[ev:movil_401]], [[ev:medio_400]], [[ev:404_acceso]]) |
| `POST accesos/invitacion/` | Canje público de un QR | **Sin JWT** (con límite por IP) | `codigo_qr`, `acceso` | 201, 400, 404, 429 (ev. [[ev:qr_ok]], [[ev:qr_reuso]], [[ev:qr_otra_puerta]]–[[ev:qr_desconocido]]) |
| `GET/POST intentos-acceso/` · `GET intentos-acceso/{id}/` | Historial; intento móvil (ruta de la entrega anterior) | Cada uno lo suyo; el administrador, su terreno | filtros `persona`, `acceso`, `terreno`, `resultado`, `medio`, `desde`, `hasta` | 200, 201, 400, 405 (ev. [[ev:historial_p1]], [[ev:historial_p2]], [[ev:alcance]]) |
| `GET/POST invitaciones/` · `GET invitaciones/{id}/` | Crear y consultar invitaciones QR | Crear: propietario administrador con ese acceso o administrador del terreno · ver: el solicitante y el administrador | `nombre_invitado`, `acceso` | 201, 400, 403 (ev. [[ev:inv_crear]], [[ev:inv_duracion_cliente]], [[ev:inv_403]]) |
| `GET invitaciones/{id}/qr/` | Imagen PNG del QR (contiene `codigo_qr`) | Solicitante, administrador | — (`Accept: image/png`) | 200, 403 (ev. [[ev:qr_png]]) |
| `POST invitaciones/{id}/revocar/` | Revocar una invitación | Solicitante, administrador del terreno | — | 200, 400, 403 (ev. [[ev:revocar]]) |
| `PATCH/POST invitaciones/{id}/duracion/` | Ajustar una invitación vigente (auditado) | Administrador del terreno, personal | `duracion_minutos` 1..1440 | 200, 400, 403 (ev. [[ev:ajuste_403]]–[[ev:ajuste_usada]]) |
| `GET ajustes-duracion/` · `ajustes-duracion/{id}/` | Auditoría de duración | Administrador del terreno, personal | filtros `terreno`, `invitacion` | 200 (ev. [[ev:auditoria]]) |

## 5.3 Ejemplos de solicitud y respuesta

Mostramos tres ejemplos con distinta autenticación: el login, que es público; un intento con JWT, y la creación de una invitación. El anexo tiene una solicitud con su respuesta para cada grupo de rutas.

**Login** (público, evidencia [[ev:login]]):

```
POST /api/token/
{"username": "ana", "password": "«oculto»"}

200 {"refresh": "«oculto»", "access": "«oculto»"}
```

**Intento móvil** (con el JWT de Ema, evidencia [[ev:movil_ok]]). El cliente solo dice el acceso y el servidor decide el resto:

```
POST /api/accesos/movil/                 Authorization: Bearer <access de ema>
{"acceso": 10}

201 {"id": 146, "acceso": 10, "acceso_nombre": "Puerta Casa 7", "resultado": "permitido",
     "motivo": "Autorización vigente: residente", "medio": "movil", "persona": 6,
     "persona_nombre": "Ema Fuentes Araya", "vivienda": "EB-C-07", ...}
```

**Crear una invitación** (con el JWT de Ana, evidencia [[ev:inv_crear]]):

```
POST /api/invitaciones/                  Authorization: Bearer <access de ana>
{"nombre_invitado": "Camila Soto", "acceso": 1}

201 {"id": 4, "nombre_invitado": "Camila Soto", "acceso": 1, "duracion_minutos": 30,
     "vence_en": "2026-12-13T01:05:52-03:00", "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/4/qr/",
     "codigo_qr": "«oculto: 64 caracteres hexadecimales»"}
```

El README (secciones 4 a 14) documenta cada ruta con más ejemplos, y la colección `docs/apidog_smartconnect.json` (carpetas A a Q, 246 peticiones con sus pruebas) las ejecuta todas.

# 6. Autenticación, roles y permisos

Para la autenticación usamos JWT con `djangorestframework-simplejwt`, y para los permisos escribimos una política por recurso en `config/permisos.py`. Algo que tuvimos siempre presente es que el token solo dice **quién** es la persona: **qué puede hacer** lo deciden sus vínculos con terrenos, viviendas y accesos, y eso se revisa en el servidor en cada solicitud.

## 6.1 Login y JWT

- `POST /api/token/` con `username` y `password` devuelve dos tokens: un `access`, que dura 30 minutos, y un `refresh`, que dura un día.
- Las rutas protegidas reciben el access en el encabezado `Authorization: Bearer <access>`.
- Cuando el access vence, `POST /api/token/refresh/` con el refresh entrega uno nuevo sin volver a pedir la contraseña.
- Sin token, con un token inválido o con una cuenta desactivada, la respuesta es **401**. Si el administrador bloquea a una persona, su token deja de servir de inmediato y tampoco puede renovarlo ni volver a entrar.

Dejamos el access corto para que, si alguien lo roba, le sirva poco tiempo; el refresh dura más para no pedir la clave a cada rato.

## 6.2 Rutas públicas y protegidas

Las rutas públicas son `GET /api/info/`, `POST /api/token/`, `POST /api/token/refresh/`, `POST /api/registro/` y `POST /api/accesos/invitacion/`, que es el canje del QR y tiene un límite de 30 intentos por minuto por IP. Todas las demás piden JWT, con una excepción: `POST /api/accesos/uid/`, que solo acepta la clave del lector.

## 6.3 Roles

En la Tabla 7 se resume qué puede hacer cada rol.

Tabla: Permisos por rol

| Rol / cuenta | Puede |
|---|---|
| Personal (cuenta `admin`, marcada como staff en Django) | Todo |
| Administrador del terreno | Gestionar viviendas, puntos, credenciales y personas de **sus** terrenos; aprobar y bloquear; ver el historial de sus terrenos; cambiar y ajustar la duración de las invitaciones; revocar invitaciones de su terreno |
| Propietario administrador | Asignar personas y entregar llaves en **su** vivienda, solo para los accesos que él mismo tiene; invitar por QR a esos accesos; revocar sus invitaciones; ver su historial y el de quienes incorporó |
| Propietario, arrendatario, residente, invitado | Ver sus viviendas, sus accesos y su historial; no invitan |
| Trabajador | Ver el terreno y los puntos que tiene permitidos, y su historial; no invita |
| Operador | Consultar los maestros de su terreno (personas, viviendas, puntos, credenciales); si intenta modificar recibe **403** |

## 6.4 Cómo se protege la información de otros terrenos

Cada ViewSet declara una política de `config/permisos.py` y la aplica en dos lugares. En los listados, `limitar_alcance` recorta el queryset al alcance del usuario **antes** de filtrar, ordenar y paginar; por eso un listado nunca muestra registros de otros terrenos o viviendas, aunque se use un filtro para pedirlos (evidencia [[ev:alcance]]). En el detalle y en las modificaciones, la política revisa el objeto concreto y responde **403** si está fuera de su alcance.

La autoridad se revisa por terreno, por vivienda **y por acceso**. Administrar una vivienda no da acceso al historial completo del terreno, y un propietario administrador no puede dar ni invitar por un acceso que él mismo no tiene.

# 7. Reglas de negocio e invitaciones temporales

En esta sección explicamos las reglas que decide el servidor: quién puede autorizar, cómo se identifica a quien entra, cuándo se permite el paso y cómo funcionan las invitaciones QR.

## 7.1 Quién asigna personas y autoriza accesos

- Dentro de una vivienda, quien incorpora personas es su **propietario administrador** (o el personal), y solo con los accesos que él mismo tiene. El administrador del terreno no asigna directamente (**403**): administra el terreno, no a las personas de cada vivienda.
- El administrador del terreno incorpora personas **aprobando su registro**: verifica el documento, activa la cuenta y aprueba la solicitud de vivienda con sus accesos.
- Una asignación se rechaza con **400**, sin cambiar la base, si la persona ya está asignada, si el rol no corresponde (por ejemplo, un rol de terreno en una vivienda), si se incluye la puerta de otra vivienda o si la fecha de término es anterior a la de inicio (evidencias [[ev:asignar]] a [[ev:asignar_revocar]]).

## 7.2 Identificación en cada medio

Los tres medios cambian la forma de saber **quién** quiere entrar; la regla para decidir es la misma. El campo `medio` lo pone el servidor según la ruta, y si el cliente lo envía la respuesta es **400**.

Tabla: Identificación de quien ingresa según el medio

| Medio | Quién se identifica | Cómo |
|---|---|---|
| UID | El titular de la credencial | El lector se autentica con su clave; el UID identifica la credencial y a su titular; el acceso es el del lector |
| Móvil | La persona del JWT | `request.user` → Persona, y el cuerpo solo trae `{"acceso": id}`. La cercanía se simula: si la app informa `distancia_m` mayor a 50 m, se deniega |
| QR | El invitado de la invitación | El código (64 caracteres hexadecimales aleatorios) funciona como credencial; no necesita cuenta |

## 7.3 Condiciones para permitir o denegar

Se permite el paso cuando se cumplen todas estas condiciones: la credencial está activa (solo en UID), la persona está activa, el acceso está habilitado y existe una autorización **vigente** (activa y con la fecha de hoy dentro de su período) que **incluye ese acceso**. Si falta alguna, el intento queda denegado con un motivo que explica por qué, como se ve en la Tabla 9.

Tabla: Motivos de un intento denegado

| Motivo | Cuándo |
|---|---|
| Credencial desconocida | El UID no corresponde a ninguna credencial (el intento queda sin persona) |
| Credencial bloqueada / Credencial perdida | La tarjeta existe pero no está activa |
| Titular desactivado | La persona dueña de la tarjeta fue bloqueada |
| Punto de acceso no autorizado | Tiene autorización en el terreno, pero no para ese acceso |
| Autorización vencida o revocada | Tuvo permiso para ese acceso, pero ya no está vigente |
| Sin autorización en este terreno | No tiene ningún vínculo con ese terreno |
| Punto de acceso deshabilitado | El acceso está desactivado |
| Fuera del rango de cercanía | El celular informó más de 50 m |

## 7.4 Creación de una invitación

Una persona con cuenta crea la invitación con `POST /api/invitaciones/` y su JWT. Tiene que poder autorizar ese acceso: debe ser propietario administrador vigente con ese acceso, o administrador del terreno. El servidor genera el código, toma la duración del terreno, calcula `vence_en = emitida_en + duración` y devuelve `link_qr`, que entrega la imagen PNG, y `codigo_qr`, que es el mismo valor que va dentro del QR. El cliente no puede imponer la duración (**400**). Solo el solicitante y el administrador ven el código o la imagen; conocer el id no basta (**403**). Compartir el QR con el invitado es tarea del solicitante.

## 7.5 Duración y su ajuste

La duración predeterminada es de **30 minutos** desde la emisión. El administrador del terreno puede cambiarla para su terreno, y ese cambio afecta solo a las invitaciones **nuevas** (evidencias [[ev:predeterminada]] y [[ev:inv_45]]).

También puede ajustar una invitación que siga vigente. El vencimiento se recalcula **desde la misma emisión**, no desde el momento del ajuste, y el QR que ya tiene el invitado queda con el vencimiento nuevo, porque el servidor lo consulta al canjear. Los límites son de 1 a 1440 minutos. Cada cambio queda en `AjusteDuracion` con quién lo hizo, cuándo, el valor anterior y el nuevo. Una invitación utilizada, revocada o vencida no se puede reactivar (**400**).

## 7.6 Revocación y uso único

La invitación la puede revocar su solicitante o el administrador del terreno. El canje, en cambio, es público (`POST /api/accesos/invitacion/`): el servidor revisa el código, el acceso, si fue revocada, si ya se usó, si venció, si el acceso está habilitado y si el solicitante todavía puede autorizar ese acceso. Probar el QR en otra puerta deja el intento denegado y **no consume** la invitación.

Para que el QR sirva **una sola vez**, incluso si llegan dos canjes al mismo tiempo, el consumo es un `UPDATE … SET estado='utilizada' WHERE id=… AND estado='vigente' AND vence_en > ahora` dentro de `transaction.atomic()`. La base de datos deja que una sola petición cambie esa fila; las demás actualizan cero filas y quedan como "Invitación ya utilizada". El consumo y el intento se guardan en la misma transacción. Lo comprobamos con `docs/prueba_canje_simultaneo.py`, que lanza varios canjes simultáneos y obtiene exactamente un permitido.

Si el canje se permite, la respuesta muestra **quién es** el invitado y **quién lo invitó y desde dónde** ("Ana Rojas Pinto, propietario administrador de LR-A-101" o "administrador del terreno"), la vigencia y el último ajuste de duración con quién lo hizo (evidencia [[ev:qr_ok]]). Un rechazo no muestra nombres, porque cualquiera puede mandar un código inventado. En el historial queda la invitación con su invitado y su solicitante, pero **nunca el código**.

## 7.7 Ejemplos de operaciones permitidas y rechazadas

En la Tabla 10 se resumen ejemplos de cada regla, con la evidencia del anexo donde se ve la solicitud y la respuesta.

Tabla: Operaciones permitidas y rechazadas

| Operación | Resultado | Evidencia |
|---|---|---|
| Ana asigna a Lucas como residente de su departamento | 201, asignación creada | [[ev:asignar]] |
| La misma asignación por segunda vez | 400, no cambia la base | [[ev:asignar_dup]] |
| Ana asigna en una vivienda que no administra | 403 | [[ev:asignar_403]] |
| Tarjeta activa de Ana en Peatonal Norte | 201, permitido | [[ev:uid_ok]] |
| Tarjeta bloqueada de Lucas | 201, denegado | [[ev:uid_bloqueada]] |
| Ema por móvil en una puerta que no es suya | 201, denegado | [[ev:movil_no]] |
| Canje del QR de Camila en su puerta | 201, permitido | [[ev:qr_ok]] |
| Segundo canje del mismo QR | 201, denegado "Invitación ya utilizada" | [[ev:qr_reuso]] |
| QR en otra puerta (no se consume) y luego en la correcta | 201 denegado, después 201 permitido | [[ev:qr_otra_puerta]], [[ev:qr_puerta_ok]] |
| Canje de una invitación revocada o vencida | 201, denegado | [[ev:qr_revocada]], [[ev:qr_vencida]] |
| La solicitante intenta ajustar la duración | 403 | [[ev:ajuste_403]] |

# 8. Paginación, ordenamiento y filtros

Todos los listados de la API funcionan igual: se paginan, se ordenan con un mismo parámetro y algunos tienen filtros propios. Los permisos se aplican primero, después los filtros, luego el orden y al final la paginación.

## 8.1 Paginación

Todas las colecciones responden `{"count", "next", "previous", "results"}`, de modo que el cliente sabe cuántos registros hay y tiene la URL de la página siguiente y la anterior. El detalle de un objeto, `/api/info/` y las respuestas de las operaciones devuelven un solo objeto, sin paginar.

Tabla: Parámetros de paginación

| Parámetro | Uso | Valor por defecto |
|---|---|---|
| `?page=N` | Número de página | 1 |
| `?page_size=N` | Registros por página | 10, con un máximo de 100 |

## 8.2 Ordenamiento

`?ordering=campo` ordena de forma ascendente y `?ordering=-campo` de forma descendente; se pueden combinar varios campos separados por coma. Siempre agregamos el `id` como **desempate**, en la misma dirección que el primer campo, para que ninguna fila se repita ni se salte al cambiar de página. Un atributo que no está permitido responde **400** con la lista de los válidos. La Tabla 12 muestra los atributos de cada listado.

Tabla: Atributos de ordenamiento por listado

| Listado | Atributos | Orden predeterminado |
|---|---|---|
| personas | id, apellidos, nombres, rut, email, creado_en | id |
| terrenos | id, codigo, nombre, creado_en | id |
| edificios | id, nombre, pisos, terreno | id |
| viviendas | id, codigo, numero, tipo, terreno | id |
| puntos-acceso | id, nombre, tipo, terreno | id |
| asignaciones / llaves | id, fecha_inicio, fecha_fin, persona, vivienda | id |
| credenciales | id, uid, estado, fecha_emision | id |
| intentos-acceso | fecha, id, resultado, acceso | -fecha (más reciente primero) |
| invitaciones | id, emitida_en, vence_en, nombre_invitado | -emitida_en |
| ajustes-duracion | id, fecha_hora | -fecha_hora |

## 8.3 Filtros

Elegimos los filtros pensando en lo que cada perfil necesita revisar. Están en la Tabla 13; un valor mal escrito responde **400** en vez de ignorarse.

Tabla: Filtros por listado

| Listado | Filtros | Para qué |
|---|---|---|
| personas | `buscar`, `activo` | Encontrar a alguien y ver las cuentas pendientes de aprobación |
| terrenos | `buscar`, `administrador`, `activo` | Ver los terrenos de un administrador |
| viviendas | `tipo`, `terreno`, `edificio`, `activa` | Separar casas de departamentos y ver las de una torre |
| puntos-acceso | `terreno`, `tipo`, `ambito`, `activo`, `buscar` | Distinguir entradas, halls y puertas |
| asignaciones | `vivienda`, `persona`, `rol`, `activa` | Revisar quién vive dónde |
| intentos-acceso | `persona`, `acceso`, `terreno`, `resultado`, `medio`, `desde`, `hasta` | Auditar los intentos; `desde` y `hasta` son días en hora de Chile |
| credenciales | `persona`, `estado`, `uid` | Encontrar una tarjeta o ver las bloqueadas |
| invitaciones | `estado` (incluye `vencida`), `acceso` | Ver cuáles siguen sirviendo |
| ajustes-duracion | `terreno`, `invitacion` | Auditar los cambios de duración |

## 8.4 Ejemplos de consultas

- `/api/intentos-acceso/?page=2`: segunda página del historial (evidencia [[ev:historial_p2]]).
- `/api/terrenos/?ordering=nombre` y `?ordering=-nombre`: terrenos por nombre ascendente y descendente (evidencias [[ev:orden_asc]] y [[ev:orden_desc]]).
- `/api/intentos-acceso/?medio=qr&resultado=denegado`: canjes de QR rechazados.
- `/api/intentos-acceso/?desde=2026-12-01&hasta=2026-12-15`: intentos de esos días.
- `/api/invitaciones/?estado=vigente`: invitaciones que todavía se pueden usar.

# 9. Validaciones y manejo de errores

Las validaciones están en los serializers y, las más importantes, también en la base de datos. Cuando algo falla, la API responde siempre en JSON y dice qué campo tiene el problema.

## 9.1 Validaciones implementadas

- UID de la credencial en hexadecimal y único (sin distinguir mayúsculas).
- RUT con dígito verificador válido; RUT, email, código de terreno y código de vivienda únicos.
- Nombres de al menos 3 caracteres.
- Estados y tipos dentro de los valores permitidos.
- Asociaciones que existen y son del mismo terreno: vivienda, edificio y accesos.
- Casa sin edificio y departamento con edificio; un acceso es de un edificio o de una vivienda, no de ambos.
- `fecha_fin ≥ fecha_inicio` y `vence_en > emitida_en`.
- Duración entera y positiva, entre 1 y 1440 minutos.
- Una persona no puede tener dos asignaciones vigentes a la misma vivienda.
- El cliente no envía los campos que decide el servidor (`medio`, `resultado`, `persona`, `duracion_minutos`, `codigo`): si los manda, responde **400**.

## 9.2 Errores en JSON

Dentro de la API, Django REST Framework ya responde los errores en JSON. Para las rutas que no existen, con `DEBUG=False`, agregamos `handler404`, `handler400`, `handler403` y `handler500` en `config/errores.py`, que también responden JSON. En la Tabla 14 hay un ejemplo de cada caso.

Tabla: Ejemplos de respuestas de error

| Código | Ejemplo |
|---|---|
| 400 | `{"nombre": ["Debe tener al menos 3 caracteres."]}` · `{"uid": ["Ya existe una credencial con este UID."]}` (evidencias [[ev:nombre_corto]] y [[ev:uid_repetido]]) |
| 401 | `{"detail": "Las credenciales de autenticación no se proveyeron."}` (evidencias [[ev:sin_token]] y [[ev:movil_401]]) |
| 403 | `{"detail": "No tienes permiso para realizar esta acción sobre este recurso."}` (evidencia [[ev:403]]) |
| 404 objeto | `GET /api/terrenos/99999/` → `{"detail": "No encontrado."}` (evidencia [[ev:404_objeto]]) |
| 404 ruta | `GET /api/no-existe/` → `{"detail": "La ruta /api/no-existe/ no existe."}` (evidencia [[ev:404_ruta]]) |

## 9.3 Error de la solicitud frente a un intento denegado

Distinguimos dos situaciones que pueden parecer iguales. Si a la solicitud le falta autenticación, el cuerpo es inválido o el acceso no existe, la respuesta es **401, 400 o 404** y **no** se guarda ningún intento: la solicitud estaba mal hecha. En cambio, una solicitud bien hecha siempre responde **201** y crea un intento, cuyo `resultado` puede ser `permitido` o `denegado` con su motivo (evidencias [[ev:uid_ok]] a [[ev:qr_reuso]]). Un denegado no es un error: es la respuesta correcta a alguien que no tiene permiso, y queda en el historial.

# 10. Pruebas de funcionamiento desde AWS

Las evidencias del Anexo B las genera el script `docs/informe/capturar_evidencias.py`, que ejecuta las solicitudes contra la URL pública y anota el método, la URL, los datos enviados y la respuesta. Las contraseñas, los tokens, las claves de lector y los códigos QR aparecen como «oculto», y al terminar el script revoca las invitaciones que quedaron vigentes, para que no quede ningún código activo.

## 10.1 Las seis pruebas del negocio

En la Tabla 15 están las seis pruebas obligatorias. Cada una muestra la solicitud, la respuesta y el **registro persistido**, leído después desde el historial.

Tabla: Pruebas de acceso permitido y denegado por medio

| Medio | Permitido | Denegado |
|---|---|---|
| UID | Evidencia [[ev:uid_ok]]: tarjeta activa de Ana en Peatonal Norte | Evidencia [[ev:uid_bloqueada]]: tarjeta bloqueada · Evidencia [[ev:uid_sin_permiso]]: titular sin permiso |
| Móvil | Evidencia [[ev:movil_ok]]: Ema en la Puerta Casa 7 | Evidencia [[ev:movil_no]]: Ema en el Portón Principal |
| QR | Evidencia [[ev:qr_ok]]: invitación vigente | Evidencia [[ev:qr_reuso]]: segundo canje del mismo código |

## 10.2 Otras pruebas

Además de las seis pruebas, el anexo incluye:

- el CRUD completo de un maestro (puntos de acceso) y la consulta de los otros (evidencias [[ev:crud_crear]] a [[ev:edificios]]);
- la asignación de una persona a una vivienda con sus rechazos ([[ev:asignar]] a [[ev:asignar_revocar]]), el registro con aprobación ([[ev:registro]] a [[ev:activar]]) y una llave ([[ev:llave]]);
- un trabajador sin vivienda que entra por UID y por móvil ([[ev:trab_uid]] y [[ev:trab_movil]]);
- una invitación usada en un acceso distinto al autorizado, que no se consume ([[ev:qr_otra_puerta]] y [[ev:qr_puerta_ok]]), un código desconocido ([[ev:qr_desconocido]]), una invitación revocada ([[ev:inv3]] a [[ev:qr_revocada]]) y una vencida ([[ev:qr_vencida]]);
- el ajuste autorizado y rechazado de la duración, con su auditoría ([[ev:inv4]] a [[ev:auditoria]]);
- el historial con paginación, orden y alcance ([[ev:historial_p1]] a [[ev:alcance]]);
- validaciones y permisos ([[ev:movil_401]] a [[ev:404_acceso]]).

## 10.3 Pruebas automáticas

Además de las evidencias, el proyecto tiene **204 pruebas automáticas** (`python manage.py test`) y la colección de Apidog con **246 peticiones** y sus pruebas. Las 204 pasan con SQLite y con MariaDB; con MariaDB corre también la prueba de canjes simultáneos con hilos, que con SQLite se salta. En AWS repetimos todo dos veces, y una tercera después de reiniciar la instancia: la colección pasó 246 de 246, las evidencias 68 de 68, diez canjes simultáneos del mismo QR dieron exactamente un permitido y las 204 pruebas automáticas pasaron en el propio servidor con MariaDB 10.11. Para repetir la colección completa sin abrir Apidog dejamos `docs/correr_coleccion.js`, que ejecuta las 246 peticiones con sus pruebas y muestra el resultado de cada carpeta.

## 10.4 Datos de prueba y semillas

Para que las pruebas se puedan repetir dejamos dos comandos. `python manage.py cargar_datos --reset` carga los datos base del enunciado: dos terrenos (Condominio Los Robles y Condominio El Bosque), sus viviendas y accesos, ocho personas con roles distintos, sus credenciales y cuatro lectores UID. Siempre deja los mismos id, por eso la colección puede usarlos.

`python manage.py semillas` agrega encima unos 100 registros por maestro: 100 terrenos demo, 100 viviendas, 101 puntos de acceso, 113 personas con sus cuentas y 120 intentos, más credenciales, dos lectores, invitaciones de ejemplo (una utilizada, una revocada y una vencida, ninguna vigente) y un ajuste de duración auditado. Cada objeto pasa por `full_clean()`, así que cumple las mismas reglas que la API: casas sin edificio, departamentos con edificio, puntos del mismo terreno y autorizaciones vigentes. Las cuentas de escenario cubren los casos de la pauta: `residente.demo`, `trabajador.demo` (sin vivienda), `sinpermiso.demo`, `propietario.demo`, `operador.demo` y `admin.demo01` a `admin.demo10`.

El comando se puede repetir sin duplicar nada, porque cada registro tiene un identificador estable (id desde 1001, código, RUT, usuario o fecha fija) y se busca antes de crearlo. La Tabla 16 muestra el resultado.

Tabla: Resultado de las semillas

| Ejecución | Resultado |
|---|---|
| Primera vez | "Semillas cargadas: 925 registros nuevos" |
| Segunda vez | "Las semillas ya estaban cargadas: no se duplicó nada." |
| Totales en la base | Personas 122, terrenos 102, viviendas 105, puntos de acceso 111, intentos 142 |

# 11. Despliegue y configuración en AWS

Publicamos la API en una instancia EC2 de AWS con su propia IP elástica y HTTPS. El paso a paso completo está en `docs/despliegue_aws.md`, y los archivos de configuración del servidor en la carpeta `despliegue/`.

## 11.1 Servicios utilizados

En la Tabla 17 están los datos del servidor y los servicios que usamos.

Tabla: Datos del despliegue en AWS

| Elemento | Valor |
|---|---|
| IP elástica | 52.73.23.163 |
| URL HTTPS | https://52-73-23-163.sslip.io (certificado de Let's Encrypt con renovación automática) |
| Servicios | EC2 (Amazon Linux 2023, t3.large) en AWS Academy, IP elástica y grupo de seguridad con 80 y 443 abiertos y 22 (SSH) solo desde nuestra IP |
| Software | nginx (HTTPS con Let's Encrypt), gunicorn (servicio systemd), Python 3.13, MariaDB 10.11 en la misma instancia |

nginx recibe las conexiones en los puertos 80 y 443 y se las pasa a gunicorn, que corre Django en `127.0.0.1:8000` como servicio de systemd, así que arranca solo cuando se enciende la instancia. MariaDB queda en la misma máquina y el puerto 3306 no se abre a internet. Como el certificado gratuito de Let's Encrypt se emite para un nombre de dominio y no para una IP, usamos `52-73-23-163.sslip.io` (la IP con guiones), un nombre que apunta solo a la IP elástica sin tener que comprar un dominio.

## 11.2 Pasos para ejecutar el proyecto en el servidor

1. Crear la instancia EC2, abrir los puertos 80 y 443 a todos y el 22 solo a nuestra IP, y asociarle una IP elástica.
2. Instalar `git`, `nginx`, `python3.13` y `mariadb1011-server`, crear la base y el usuario `smartconnect` y dejar MariaDB escuchando solo en `127.0.0.1`.
3. Clonar el repositorio, crear el entorno virtual e instalar `requirements-aws.txt` (las dependencias más gunicorn y mysqlclient).
4. Crear el `.env` de producción (sección 11.3).
5. Ejecutar `migrate`, `createcachetable`, `cargar_datos --reset`, `semillas` y `collectstatic`, y revisar con `check --deploy`.
6. Instalar el servicio de gunicorn y la configuración de nginx, pedir el certificado con certbot y activar su renovación automática.

## 11.3 Variables de entorno

Las variables se leen del archivo `.env`, que no se sube al repositorio. `.env.example` documenta cada variable sin valores secretos. En el servidor usamos:

- `DEBUG=False`;
- `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` con el dominio;
- `DB_ENGINE=mysql`, con el usuario `smartconnect`, que solo tiene permisos sobre su base y solo se conecta desde la misma máquina;
- `NUM_PROXIES=1`, para que el límite de canjes use la IP real que agrega nginx y no una que invente el cliente;
- `HTTPS=True`, que activa la redirección a HTTPS y HSTS;
- `SECRET_KEY`, `CLAVE_PRUEBA` y `CLAVE_LECTORES` propias del servidor.

Con esta configuración, `python manage.py check --deploy` termina sin problemas.

## 11.4 Evidencias desde AWS

Las Figuras 3 a 11 muestran el servidor en la consola de AWS y la API respondiendo desde la URL pública, con Apidog usando un entorno que apunta a `https://52-73-23-163.sslip.io`. En las capturas tapamos el número de la cuenta, nuestra IP, los tokens y el código del QR. En las capturas de Apidog, el aviso rojo «HTTP Status Code should be 200» lo agrega Apidog por su cuenta al importar la colección; las pruebas que escribimos son las de *Assertion Results*, y todas pasan.

Figura: Instancia EC2 en ejecución con su IP elástica

![Instancia EC2 en ejecución con su IP elástica](capturas/01_ec2.png)

Figura: IP elástica 52.73.23.163 asociada a la instancia

![IP elástica 52.73.23.163 asociada a la instancia](capturas/02_ip_elastica.png)

Figura: Reglas de entrada: HTTP y HTTPS abiertos, SSH solo desde nuestra IP y el puerto 3306 cerrado

![Reglas de entrada: HTTP y HTTPS abiertos, SSH solo desde nuestra IP y el puerto 3306 cerrado](capturas/03_security_group.png)

Figura: GET /api/info/ por HTTPS desde el navegador

![GET /api/info/ por HTTPS desde el navegador](capturas/04_https.png)

Figura: Login JWT contra AWS (tokens ocultos)

![Login JWT contra AWS (tokens ocultos)](capturas/06_login.png)

Figura: Ruta protegida sin token: 401

![Ruta protegida sin token: 401](capturas/07_sin_token_401.png)

Figura: La misma ruta con el token de Ana: 200 y solo sus viviendas

![La misma ruta con el token de Ana: 200 y solo sus viviendas](capturas/08_con_token_200.png)

Figura: Ana crea una invitación para Camila: duración de 30 minutos, link_qr y codigo_qr (oculto)

![Ana crea una invitación para Camila: duración de 30 minutos, link_qr y codigo_qr (oculto)](capturas/09_qr_creada.png)

Figura: Canje público del QR: permitido, con quién es el invitado y quién lo invitó

![Canje público del QR: permitido, con quién es el invitado y quién lo invitó](capturas/10_qr_permitido.png)

# 12. Repositorio y aportes

Trabajamos en un repositorio de GitHub, con una rama para cada parte y pull requests para pasar los cambios a `main`; en general, cada pull request lo integró el compañero que no lo escribió. El registro de trabajo es el propio historial del repositorio.

## 12.1 Repositorio y commit entregado

**Repositorio:** https://github.com/yuudhar/smartconnect · **commit entregado:** `1b22eb7`

## 12.2 Aportes de cada integrante

Los aportes se pueden comprobar en GitHub: cada uno corresponde a los pull requests que abrió ese integrante y a sus commits en `main`. En la Tabla 18 se ven por persona y en la Tabla 19 por aplicación de Django; los conteos corresponden al commit entregado (`1b22eb7`).

Tabla: Pull requests y commits por integrante

| Integrante (usuario GitHub) | Pull requests propios | Commits en `main` (sin merges) |
|---|---|---|
| Matías Cavieres Mora (`yuudhar`) | #1 CRUD de personas · #6 asignación persona–vivienda · #7 README, ER v4 y colección · #8 registro con aprobación y llaves · #9 semillas, intentos e historial · #10 limpieza del repositorio · #11 Fase A: info, paginación, orden, errores y `.env` · #13 Fase C: lector UID, credenciales y operador · #14 Fase D: invitaciones QR · #17 Fase F: despliegue AWS · #18 colección, README e informe · #19 formato del informe y correcciones finales · #20 guía de despliegue tras el ensayo en AWS · #21 informe con evidencias desde AWS | 15 |
| Matías Quiroz Nuñez (`matiasquiroztrabajos-code`) | #2 CRUD de viviendas · #3 CRUD de terrenos · #4 CRUD de puntos de acceso · #5 login JWT y permisos · #12 Fase B: medios y acceso móvil · #15 Fase E: semillas del cierre · #16 diagrama ER v7 y modelo físico | 8 |

Tabla: Aportes por aplicación de Django (pull request entre paréntesis y commits que tocan esa carpeta)

| Aplicación | Matías Cavieres Mora | Matías Quiroz Nuñez | Commits (Cavieres / Quiroz) |
|---|---|---|---|
| `personas` | CRUD de personas con validación de RUT (#1); registro con aprobación, activar y desactivar (#8); credenciales RFID (#13) | Ajustes de permisos por terreno y vivienda (#5) | 5 / 1 |
| `viviendas` | Duración predeterminada de invitaciones en el terreno (#14); paginación y orden (#11) | CRUD de viviendas con reglas casa/departamento (#2); CRUD de terrenos (#3) | 4 / 3 |
| `accesos` | Asignación persona–vivienda (#6); llaves del propietario (#8); intentos e historial (#9); lector UID (#13); invitaciones QR, canje y auditoría (#14) | CRUD de puntos de acceso (#4); acceso móvil y medios uid/movil/qr (#12); semillas del cierre (#15) | 9 / 4 |
| `config` | Paginación, orden, `/api/info/`, errores JSON y `.env` (#11); rol operador (#13); configuración de producción (#17) | Login JWT y permisos por terreno y vivienda (#5) | 9 / 2 |
| `docs` y `despliegue` | README, colección Apidog, despliegue AWS e informe (#7, #11, #17, #18, #19, #20, #21) | Diagrama ER v7 y modelo físico (#16) | 13 / 3 |

Para verlo: https://github.com/yuudhar/smartconnect/pulls?q=is%3Apr+is%3Aclosed (pull requests) y `git shortlog -sn --no-merges main` (commits por autor).

## 12.3 Ramas y pull requests

Cada parte se desarrolló en una rama propia (`feature/…` para las funcionalidades y `chore/…` para la limpieza) y se integró a `main` con un pull request. La Tabla 20 es la lista tomada de GitHub (*Pull requests → Closed*).

Tabla: Pull requests del repositorio

| PR | Rama | Título | Autor | Integrado por | Fecha |
|---|---|---|---|---|---|
| #1 | `feature/personas` | CRUD de Personas con validación de RUT | Cavieres | Cavieres | 2026-11-24 |
| #2 | `feature/viviendas` | CRUD de Viviendas con reglas casa/departamento | Quiroz | Cavieres | 2026-11-25 |
| #3 | `feature/terrenos` | Agrega CRUD de terrenos | Quiroz | Cavieres | 2026-11-25 |
| #4 | `feature/puntos-acceso` | Agrego los puntos acceso | Quiroz | Cavieres | 2026-11-25 |
| #5 | `feature/jwt-permisos` | Agrega los login JWT y permisos por terreno y vivienda | Quiroz | Cavieres | 2026-11-26 |
| #6 | `feature/asignaciones` | Agrega operacion: asignar persona a vivienda | Cavieres | Quiroz | 2026-11-26 |
| #7 | `feature/documentacion` | Actualiza README, ER v4 y coleccion Apidog | Cavieres | Quiroz | 2026-11-26 |
| #8 | `feature/registro-llaves` | Registro con aprobacion, llaves y bloqueo con token | Cavieres | Cavieres | 2026-12-02 |
| #9 | `feature/intentos-acceso` | Clase 4: semillas, intentos de acceso e historial | Cavieres | Cavieres | 2026-12-02 |
| #10 | `chore/quitar-guia` | Quita la guia de pruebas personal del repositorio | Cavieres | Cavieres | 2026-12-02 |
| #11 | `feature/paginacion-info` | Paginación, ordenamiento, /api/info/, errores JSON, nombres de 3 caracteres y configuración por .env | Cavieres | Cavieres | 2026-12-05 |
| #12 | `feature/medios-movil` | Fase B: medios uid/movil/qr y acceso móvil | Quiroz | Cavieres | 2026-12-06 |
| #13 | `feature/lector-uid` | Fase C: lector UID, credenciales y operador | Cavieres | Quiroz | 2026-12-07 |
| #14 | `feature/invitaciones-qr` | Fase D: invitaciones QR | Cavieres | Quiroz | 2026-12-07 |
| #15 | `feature/semillas-cierre` | Fase E: semillas del cierre | Quiroz | Cavieres | 2026-12-07 |
| #16 | `feature/diagrama-er-v7` | Diagrama ER v7 y modelo físico | Quiroz | Cavieres | 2026-12-07 |
| #17 | `feature/despliegue-aws` | Fase F: despliegue en AWS | Cavieres | Quiroz | 2026-12-08 |
| #18 | `feature/informe-coleccion` | Colección sin credenciales, README e informe | Cavieres | Quiroz | 2026-12-10 |
| #19 | `feature/formato-inacap` | Informe con formato INACAP y correcciones finales | Cavieres | Cavieres | 2026-12-13 |
| #20 | `fix/guia-despliegue` | Ajustes a la guía de despliegue tras el ensayo en AWS | Cavieres | Cavieres | 2026-12-13 |
| #21 | `feature/informe-final` | Informe con evidencias desde AWS | Cavieres | Cavieres | 2026-12-13 |

## 12.4 Instalación local

El README explica cómo instalar las dependencias, configurar el entorno, migrar y cargar los datos de prueba. En resumen:

```bash
git clone https://github.com/yuudhar/smartconnect.git && cd smartconnect
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # completar SECRET_KEY; en local DEBUG=True
python manage.py migrate
python manage.py cargar_datos --reset                    # datos del documento + lectores UID
python manage.py semillas                                # ~100 registros por maestro (no duplica)
python manage.py test                                    # 204 pruebas automáticas
python manage.py runserver
```

# 13. Limitaciones y correcciones

En esta sección dejamos claro qué quedó completo, qué problemas encontramos y cómo los corregimos, y qué limitaciones tiene la versión entregada.

## 13.1 Funcionalidades completas

Quedaron completos los cuatro CRUD maestros, el login con JWT y su renovación, y los permisos por terreno, vivienda y acceso. También funcionan las asignaciones y las llaves del propietario, el registro con aprobación del administrador, los tres medios de acceso con sus casos permitidos y denegados, las invitaciones QR de un solo uso con duración configurable y auditada, el historial con paginación, orden y filtros, las semillas reproducibles, los errores en JSON y el despliegue en AWS con HTTPS.

## 13.2 Problemas detectados y correcciones

En la Tabla 21 están los problemas que encontramos durante el cierre y cómo los corregimos.

Tabla: Problemas encontrados y cómo los corregimos

| Problema | Corrección |
|---|---|
| Los medios de la entrega anterior se llamaban `rfid` y `app` | Los migramos a `uid` y `movil` con una migración de datos que conserva el historial |
| Las listas devolvían todos los registros de una vez | Pasaron a respuestas paginadas, con orden y desempate |
| El JSON de datos iniciales no tenía los medios nuevos, el rol operador ni los lectores | Lo actualizamos |
| La imagen QR negociaba mal el formato: `Accept: image/png` respondía 406 | Ahora responde el PNG |
| El límite de canjes se podía engañar con un encabezado `X-Forwarded-For` inventado | Ahora usa la IP real que agrega nginx (`NUM_PROXIES=1`) |
| `check --deploy` marcaba como error el backend de correo de desarrollo | Lo quitamos de la configuración de producción |
| Al probar con MariaDB, el filtro del historial por día (`desde`/`hasta`) no devolvía nada: `fecha_hora__date` depende de `CONVERT_TZ` y MariaDB no trae cargadas las zonas horarias | Ahora filtra por un rango de fecha y hora en hora de Chile (desde las 00:00 de `desde` hasta antes de las 00:00 del día siguiente a `hasta`), que funciona igual en SQLite y MariaDB. Agregamos una prueba con un intento a las 23:30, que en UTC ya es el día siguiente |
| En Amazon Linux 2023 el timer que renueva el certificado de Let's Encrypt viene desactivado, así que el certificado habría vencido a los 90 días | Lo activamos (`systemctl enable --now certbot-renew.timer`) y lo agregamos a `docs/despliegue_aws.md` |
| MariaDB quedaba escuchando en todas las interfaces y solo lo protegía el grupo de seguridad | La dejamos escuchando solo en `127.0.0.1`, así el puerto 3306 no responde aunque se abra por error en AWS |
| Al correr las pruebas automáticas en el servidor fallaban con `301 != 200` | No era un error: con `HTTPS=True` el servidor redirige a HTTPS las peticiones del cliente de pruebas. En el servidor se corren con `HTTPS=False python manage.py test` y pasan las 204 |

## 13.3 Limitaciones

- La apertura física, el lector UID, la cercanía del celular y el lector QR son **simulados**. Dejamos el modelo `AperturaDispositivo` preparado para una integración real.
- No hay recuperación de contraseña, porque quedó fuera del alcance de la evaluación.
- La duración de una invitación se puede ajustar solo mientras está vigente.
- El límite de canjes cuenta por IP, así que varios invitados detrás de la misma red comparten el límite.
- La prueba con hilos que verifica el canje simultáneo dentro de la suite automática solo corre con MariaDB, donde pasa. Con SQLite se salta, y la carrera se verifica con `docs/prueba_canje_simultaneo.py` contra el servidor.

# 14. Referencias

- Amazon Web Services (2026). *Amazon EC2 User Guide* (instancias, direcciones IP elásticas y grupos de seguridad). https://docs.aws.amazon.com/ec2/
- Django Software Foundation (2026). *Django 6.1 documentation*. https://docs.djangoproject.com/en/6.1/
- Django Software Foundation (2026). *Deployment checklist* (documentación de Django 6.1). https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/
- Encode OSS (2026). *Django REST framework* (serializers, viewsets, permisos, paginación y throttling). https://www.django-rest-framework.org/
- Fielding, R., Nottingham, M. y Reschke, J. (2022). *RFC 9110: HTTP Semantics*. IETF. https://www.rfc-editor.org/rfc/rfc9110
- Gunicorn (2026). *Gunicorn documentation*. https://docs.gunicorn.org/
- Internet Security Research Group (2026). *Let's Encrypt documentation*. https://letsencrypt.org/docs/
- Jazzband (2026). *Simple JWT documentation*. https://django-rest-framework-simplejwt.readthedocs.io/
- Jones, M., Bradley, J. y Sakimura, N. (2015). *RFC 7519: JSON Web Token (JWT)*. IETF. https://www.rfc-editor.org/rfc/rfc7519
- MariaDB Foundation (2026). *MariaDB Server documentation*. https://mariadb.com/kb/en/documentation/
- nginx (2026). *nginx documentation*. https://nginx.org/en/docs/
- OWASP Foundation (2023). *OWASP API Security Top 10:2023*. https://owasp.org/API-Security/editions/2023/en/0x11-t10/
- Python Software Foundation (2026). *secrets: Generate secure random numbers for managing secrets* (documentación de Python 3.13). https://docs.python.org/3.13/library/secrets.html
- sslip.io (2026). *sslip.io: DNS that maps IP addresses embedded in hostnames*. https://sslip.io/

# Anexo A. Cumplimiento de la rúbrica

En la Tabla 22 relacionamos cada criterio de la rúbrica con la sección del informe que lo explica, las evidencias del Anexo B que lo prueban y las carpetas de la colección de Apidog (`docs/apidog_smartconnect.json`) que lo demuestran.

Tabla: Criterios de la rúbrica, dónde se explican y cómo se demuestran

| Criterio | Dónde se explica | Evidencias (Anexo B) | Colección Apidog |
|---|---|---|---|
| 1. Cuatro CRUD maestros | 4.4, 5.2 | [[ev:crud_crear]]–[[ev:maestro_viviendas]], [[ev:404_objeto]] | B (terrenos), C (puntos), F (personas), G (viviendas) |
| 2. Operación de asignación | 7.1 | [[ev:asignar]]–[[ev:asignar_revocar]] | D |
| 3. Token y permisos | 6 | [[ev:login]]–[[ev:token_malo]], [[ev:403]], [[ev:alcance]] | A, E, J |
| 4. Semillas y coherencia | 10.4, 12.4 | [[ev:qr_vencida]] (invitación vencida de las semillas) | L, Q (después de `python manage.py semillas`) |
| 5. Registro de intentos | 3.3, 7.3, 9.3 | [[ev:uid_ok]]–[[ev:trab_movil]], [[ev:medio_400]] | K, N, O |
| 6. Historial y permisos | 6.4, 8 | [[ev:historial_p1]]–[[ev:alcance]] | K, L, M |
| 7. ER y modelo físico | 4 | Figura 2, `docs/modelo_fisico.md` | — |
| 8. Git y reproducción | 12 | Tablas 18 a 20 | — |
| 9. Informe y pruebas | 10 | Anexo B completo (68 evidencias) | A a Q (246 peticiones) |
| 10. Demostración y defensa | 10.1 | [[ev:uid_ok]]–[[ev:qr_reuso]] (seis pruebas con registro persistido) | N, O, P |
| 11. Despliegue en AWS | 11 | Figuras 3 a 11; [[ev:info]]–[[ev:token_malo]], [[ev:404_ruta]] | A, M (con el entorno de Apidog apuntando a AWS) |
| 12. Invitación configurable con QR | 7.4 a 7.6 | Figuras 10 y 11; [[ev:inv_crear]]–[[ev:auditoria]] | P, Q |

# Anexo B. Evidencias de funcionamiento

<!-- EVIDENCIAS -->
