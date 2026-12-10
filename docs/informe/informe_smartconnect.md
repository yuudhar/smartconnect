# SmartConnect · Informe técnico

<div class="portada" markdown="1">

**Proyecto:** SmartConnect · API RESTful de control de acceso para conjuntos residenciales

**Asignatura:** Programación Back End (TI3041) · Evaluación Sumativa IV · INACAP sede La Serena

**Sección:** [PENDIENTE: sección]

**Docente:** Javier Ahumada

**Integrantes:** Matias Cavieres · Matias Quiroz

**Fecha de entrega:** [PENDIENTE: fecha]

**Repositorio:** https://github.com/yuudhar/smartconnect · commit entregado: [PENDIENTE: hash del commit final]

**URL de la API (AWS):** [PENDIENTE: https://IP-con-guiones.sslip.io]

</div>

## 1. Portada e identificación

Los datos de identificación están en la portada. La API informa los mismos datos en `GET /api/info/`, una ruta pública que no requiere token. Su respuesta aparece en la evidencia [[ev:info]] del anexo.

## 2. Contexto, problema y objetivo

**Problema.** Un terreno o conjunto residencial tiene casas, departamentos y varios puntos de ingreso: portones vehiculares, puertas peatonales, halls de edificio y puertas de vivienda. La administración necesita saber:

- quién puede ingresar,
- por dónde,
- con qué credencial,
- y qué pasó en cada intento.

Además necesita conservar un historial confiable. Una persona puede estar vinculada a varios terrenos y viviendas, con roles distintos en cada una. Hay trabajadores que entran sin tener vivienda, y visitas que no tienen cuenta.

**Usuarios del sistema.**

| Usuario | Qué hace en SmartConnect |
|---|---|
| Personal de SmartConnect | Administra todo el sistema (cuenta `is_staff`) |
| Administrador del terreno | Gestiona las viviendas, puntos de acceso, personas y trabajadores de sus terrenos; aprueba registros y configura la duración de las invitaciones |
| Propietario administrador | Incorpora personas a su vivienda (arrendatarios, residentes, llaves) e invita amigos por QR a los accesos que puede autorizar |
| Propietario, arrendatario, residente | Ingresan y consultan su propio historial |
| Trabajador | Ingresa a los puntos de su terreno que tiene permitidos, sin vivienda |
| Operador | Opera la caseta: consulta los maestros de su terreno, sin modificarlos |
| Invitado QR | Amigo sin cuenta que ingresa una sola vez con el código de la invitación |
| Lector UID | Dispositivo simulado que lee tarjetas o llaveros RFID y consulta la API con su propia clave |

**Objetivo.** Construir una API RESTful en Django REST Framework que haga lo siguiente:

- administra los recursos del sistema;
- aplica JWT y permisos contextuales (por terreno, vivienda y acceso);
- registra los intentos de acceso por **UID**, **móvil** y **QR**;
- responde JSON verificable desde AWS.

**Funcionalidades principales.**

- Cuatro maestros con CRUD completo: personas, terrenos, viviendas y puntos de acceso.
- Asignación de personas a viviendas, con control de autoridad y de duplicados.
- Registro con aprobación del administrador.
- Llaves que entrega el propietario administrador.
- Credenciales RFID.
- Intentos de acceso por los tres medios, con historial paginado y ordenable.
- Invitaciones QR temporales de un solo uso, con duración configurable y auditada.
- Semillas reproducibles.

> **La apertura de puertas y portones es simulada.** Un resultado `permitido` significa que la API autoriza el ingreso. No confirma una apertura física. El lector UID, la cercanía del móvil y el lector QR también son simulados, y no se requiere hardware ni aplicación móvil.

## 3. Arquitectura y organización

| App de Django | Responsabilidad |
|---|---|
| `config` | Configuración (`settings.py`, lectura del `.env`), rutas (`urls.py`), políticas de permisos (`permisos.py`), paginación, orden con desempate, errores JSON (`errores.py`) y `GET /api/info/` |
| `personas` | Personas, registro con aprobación, activar y desactivar, y credenciales RFID |
| `viviendas` | Terrenos (incluida la duración predeterminada de las invitaciones), edificios y viviendas |
| `accesos` | Roles, puntos de acceso, autorizaciones (asignaciones y llaves), intentos de acceso por los tres medios, lectores UID, invitaciones QR, auditoría de duración, y los comandos `cargar_datos`, `semillas` y `crear_lector` |

![Arquitectura y recorrido de una solicitud](arquitectura.svg)

**Recorrido de una solicitud de acceso (UID)** (los números corresponden a la figura):

1. El lector envía `POST /api/accesos/uid/` con `{"uid": "04A1B2C3D4"}` y el encabezado `Authorization: Lector <clave>`.
2. `config/urls.py` dirige la petición a `AccesoUidView`.
3. `LectorAuthentication` calcula el SHA-256 de la clave y busca un `Dispositivo` activo con ese hash. Si no lo encuentra, responde **401**. El acceso del lector queda definido por su `punto_acceso`.
4. El permiso `EsLector` solo admite lectores. Un JWT de cualquier persona responde **401**, así nadie puede suplantar a otro titular enviando un UID.
5. `LecturaUidSerializer` valida el UID: hexadecimal, entre 4 y 32 caracteres, y se convierte a mayúsculas. Si el cuerpo es inválido, la respuesta es **400** y no se crea ningún intento.
6. `decidir_acceso_uid` busca la credencial y revisa su estado y el de su titular. Después `decidir_acceso` busca una autorización vigente que incluya ese punto. El resultado es `permitido` o `denegado`, con su motivo.
7. y 8. Se guarda un `RegistroAcceso` con estos datos: fecha y hora del servidor, acceso, `medio = uid`, persona, credencial, UID recibido, autorización, resultado y motivo.
9. La API responde **201** con `intento_id`, `resultado`, `motivo` y `acceso`.

Los otros dos medios siguen el mismo camino con estas diferencias:

- **Móvil:** la persona sale de `request.user` (JWT).
- **QR:** la ruta es pública; `accesos/invitaciones.canjear` consume la invitación y guarda el intento en la misma transacción.

## 4. Modelo de base de datos

![Diagrama entidad-relación v7](../diagrama_er_v7.png)

*Versión en alta resolución: `docs/diagrama_er_v7.png` (y `docs/diagrama_er_v7.svg`, que se puede ampliar sin perder calidad).*

El diagrama se genera con `docs/generar_diagrama_er.py`. Antes de dibujar, el script compara cada tabla con los modelos y se detiene si falta o sobra una columna. El **modelo físico** está en `docs/modelo_fisico.md` y lo genera `docs/generar_modelo_fisico.py` desde los modelos. Ese documento incluye, para cada tabla, columnas, tipos de MariaDB, nulos, PK, FK, valores únicos y CHECK. El esquema SQL generado por las migraciones está en `docs/esquema_inicial.sql`.

| Entidad | Qué representa | Relaciones principales |
|---|---|---|
| Terreno | Conjunto residencial, su administrador y la duración predeterminada de las invitaciones (30 min, entre 1 y 1440) | Persona (administrador) 1 : 0..N Terreno |
| Edificio / Vivienda | Torres; casas y departamentos | Terreno 1 : 0..N Vivienda · Edificio 0..1 : 0..N Vivienda (CHECK: casa sin edificio, departamento con edificio) |
| Persona / Cuenta | Datos de la persona y su login (`auth_user`) | Persona 0..1 : 0..1 Cuenta |
| Rol | Participación contextual: `propietario_admin`, `propietario`, `arrendatario`, `residente`, `invitado` (ámbito vivienda) y `trabajador`, `operador` (ámbito terreno) | Rol 1 : 0..N Autorizacion |
| Autorizacion | Vínculo de una persona con un terreno y, si corresponde, con una vivienda; vigencia y quién la otorgó | Persona 1 : 0..N · Terreno 1 : 0..N · Vivienda 0..1 : 0..N |
| AutorizacionPunto | Accesos que permite cada autorización | Autorizacion N : M PuntoAcceso (UNIQUE del par) |
| PuntoAcceso | Puerta, portón o acceso del terreno, del edificio o de la vivienda | Terreno 1 : 0..N (CHECK: edificio o vivienda, no ambos) |
| Credencial | Tarjeta o llavero RFID: UID único y estado (activa, bloqueada, perdida) | Persona 1 : 0..N Credencial |
| Dispositivo | Lector UID simulado, con clave propia guardada como hash | PuntoAcceso 1 : 0..N Dispositivo |
| Invitacion | QR de un solo uso: solicitante, invitado sin cuenta, acceso, código, emisión, duración, vencimiento y estado | Persona 1 : 0..N · PuntoAcceso 1 : 0..N (CHECK `vence_en > emitida_en`) |
| AjusteDuracion | Auditoría: quién cambió la duración, cuándo, y los minutos anterior y nuevo | Cuenta 1 : 0..N · Terreno 1 : 0..N · Invitacion 0..1 : 0..N |
| RegistroAcceso | Cada intento: fecha del servidor, acceso, medio, resultado, motivo y la identidad que corresponda | PuntoAcceso 1 : 0..N · Persona, Credencial, Autorizacion e Invitacion 0..1 : 0..N |

Las restricciones de eliminación usan `PROTECT`. Por ejemplo, no se puede borrar una persona, un terreno o un acceso que tenga historial; la API responde **409**.

## 5. Endpoints de la API

Todas las rutas empiezan con `/api/`. Salvo que se indique otra cosa, requieren `Authorization: Bearer <access>`. Las colecciones se paginan y se ordenan (sección 8). Los números de evidencia remiten al anexo, que trae solicitudes y respuestas reales.

**Códigos comunes:**

| Código | Significado |
|---|---|
| 200 / 201 / 204 | Consulta, creación o eliminación correcta |
| 400 | Datos inválidos |
| 401 | Sin token, o token inválido |
| 403 | La acción está fuera del alcance del usuario |
| 404 | El objeto o la ruta no existe |
| 405 | El método no está permitido |
| 409 | No se puede borrar porque tiene registros relacionados |

| Método y URL | Operación | Quién | Datos | Códigos |
|---|---|---|---|---|
| `GET info/` | Información del proyecto | Público | — | 200 (ev. [[ev:info]]) |
| `POST token/` | Obtener access y refresh | Público | `username`, `password` | 200, 401 (ev. [[ev:login]]) |
| `POST token/refresh/` | Renovar el access | Público | `refresh` | 200, 401 (ev. [[ev:refresh]]) |
| `POST registro/` | Crear una cuenta pendiente de aprobación | Público | datos de persona + `vivienda`, `rol` | 201, 400 (ev. [[ev:registro]]) |
| `GET/POST personas/` · `GET/PUT/PATCH/DELETE personas/{id}/` | CRUD de personas | Personal y administradores (alcance); cada persona ve y edita sus datos | `rut`, `nombres`, `apellidos`, `email`, `telefono`; filtros `buscar`, `activo` | 200, 201, 204, 400, 403, 404, 409 (ev. [[ev:maestro_personas]], [[ev:verificar]]) |
| `POST personas/{id}/activar/` · `desactivar/` | Aprobar o bloquear a una persona | Administrador de su terreno, personal | — | 200, 403 (ev. [[ev:activar]]) |
| `GET/POST terrenos/` · `GET/PUT/PATCH/DELETE terrenos/{id}/` | CRUD de terrenos | Ver: con vínculo · crear/borrar: personal · modificar: personal o administrador | `codigo`, `nombre`, `direccion`, `administrador`, coordenadas | 200, 201, 204, 400, 403, 404, 409 (ev. [[ev:orden_asc]], [[ev:orden_desc]], [[ev:nombre_corto]], [[ev:403]], [[ev:404_objeto]]) |
| `POST/PATCH terrenos/{id}/duracion-invitaciones/` | Cambiar la duración predeterminada (auditada) | Administrador del terreno, personal | `duracion_minutos` 1..1440 | 200, 400, 403 (ev. [[ev:predeterminada]]) |
| `GET edificios/` · `edificios/{id}/` | Consultar edificios | Con vínculo al terreno | — | 200, 404 (ev. [[ev:edificios]]) |
| `GET/POST viviendas/` · `GET/PUT/PATCH/DELETE viviendas/{id}/` | CRUD de viviendas | Administrador del terreno, personal | `codigo`, `tipo`, `numero`, `terreno`, `edificio` | 200, 201, 204, 400, 403, 404, 409 (ev. [[ev:maestro_viviendas]]) |
| `GET/POST puntos-acceso/` · `GET/PUT/PATCH/DELETE puntos-acceso/{id}/` | CRUD de puntos de acceso | Administrador del terreno, personal; el operador solo consulta | `nombre`, `tipo`, `terreno`, `edificio` o `vivienda` | 200, 201, 204, 400, 403, 404, 409 (CRUD completo: ev. [[ev:crud_crear]]–[[ev:crud_404]]) |
| `GET/POST asignaciones/` · `GET asignaciones/{id}/` · `POST asignaciones/{id}/revocar/` | Asignar una persona a una vivienda | Propietario administrador de esa vivienda, administrador del terreno | `persona`, `vivienda`, `rol`, `puntos`, fechas | 201, 400, 403 (ev. [[ev:asignar]]–[[ev:asignar_revocar]]) |
| `GET/POST llaves/` · `GET llaves/{id}/` | Llave del propietario administrador (cuenta nueva con rol invitado) | Propietario administrador | datos de la persona + `vivienda`, `puntos` | 201, 400, 403 (ev. [[ev:llave]]) |
| `GET/POST credenciales/` · `GET/PUT/PATCH credenciales/{id}/` | Credenciales RFID (sin DELETE: se bloquean) | Administrador del terreno, personal; titular y operador consultan | `uid` (único), `persona`, `tipo`, `estado` | 200, 201, 400, 403 (ev. [[ev:uid_repetido]]) |
| `POST accesos/uid/` | Intento por UID | Lector (`Authorization: Lector <clave>`) | `uid`, `acceso` (opcional), `sentido` | 201, 400, 401 (ev. [[ev:uid_ok]]–[[ev:uid_sin_permiso]], [[ev:trab_uid]], [[ev:lector_401]]–[[ev:uid_400]]) |
| `POST accesos/movil/` | Intento móvil | JWT de la persona | `acceso`, `distancia_m` (opcional) | 201, 400, 401, 404 (ev. [[ev:movil_ok]], [[ev:movil_no]], [[ev:trab_movil]], [[ev:movil_401]], [[ev:medio_400]], [[ev:404_acceso]]) |
| `POST accesos/invitacion/` | Canje público de QR | **Sin JWT** (con límite por IP: 429) | `codigo_qr`, `acceso` | 201, 400, 404, 429 (ev. [[ev:qr_ok]], [[ev:qr_reuso]], [[ev:qr_otra_puerta]]–[[ev:qr_desconocido]]) |
| `GET/POST intentos-acceso/` · `GET intentos-acceso/{id}/` | Historial; intento móvil (contrato anterior) | Cada uno lo suyo; el administrador, su terreno | filtros `persona`, `acceso`, `terreno`, `resultado`, `medio`, `desde`, `hasta` | 200, 201, 400, 405 (ev. [[ev:historial_p1]], [[ev:historial_p2]], [[ev:alcance]]) |
| `GET/POST invitaciones/` · `GET invitaciones/{id}/` | Crear y consultar invitaciones QR | Crear: propietario administrador del acceso, administrador del terreno · ver: el solicitante y el administrador | `nombre_invitado`, `acceso` | 201, 400, 403 (ev. [[ev:inv_crear]], [[ev:inv_duracion_cliente]], [[ev:inv_403]]) |
| `GET invitaciones/{id}/qr/` | Imagen PNG del QR (contiene `codigo_qr`) | Solicitante, administrador | — (`Accept: image/png`) | 200, 403 (ev. [[ev:qr_png]]) |
| `POST invitaciones/{id}/revocar/` | Revocar | Solicitante, administrador del terreno | — | 200, 400, 403 (ev. [[ev:revocar]]) |
| `PATCH/POST invitaciones/{id}/duracion/` | Ajustar una invitación vigente (auditado) | Administrador del terreno, personal | `duracion_minutos` 1..1440 | 200, 400, 403 (ev. [[ev:ajuste_403]]–[[ev:ajuste_usada]]) |
| `GET ajustes-duracion/` · `ajustes-duracion/{id}/` | Auditoría de duración | Administrador del terreno, personal | filtros `terreno`, `invitacion` | 200 (ev. [[ev:auditoria]]) |

**Ejemplo (crear una invitación, contrato de la sección 7 de los requerimientos):**

```
POST /api/invitaciones/              Authorization: Bearer <access de ana>
{"nombre_invitado": "Camila Soto", "acceso": 1}

201 {"id": 4, "nombre_invitado": "Camila Soto", "acceso": 1, "duracion_minutos": 30,
     "vence_en": "2026-12-05T20:34:11-03:00", "link_qr": "https://<dominio>/api/invitaciones/4/qr/",
     "codigo_qr": "<64 caracteres hexadecimales>"}
```

El README (secciones 4 a 14) documenta cada endpoint con más ejemplos. La colección `docs/apidog_smartconnect.json` (carpetas A a Q, 246 peticiones con pruebas) ejecuta todas las rutas.

## 6. Autenticación, roles y permisos

**Login y JWT.**

- `POST /api/token/` con `username` y `password` devuelve un `access` (dura 30 minutos) y un `refresh` (dura 1 día).
- `POST /api/token/refresh/` entrega un `access` nuevo.
- Las rutas protegidas reciben `Authorization: Bearer <access>`.
- Sin token, con un token inválido o con una cuenta desactivada, la respuesta es **401**: el token de una persona bloqueada deja de servir de inmediato.

**Rutas públicas:** `GET /api/info/`, `POST /api/token/`, `POST /api/token/refresh/`, `POST /api/registro/` y `POST /api/accesos/invitacion/` (canje QR, con límite de 30 intentos por minuto por IP). Todas las demás requieren JWT. La única excepción es `POST /api/accesos/uid/`, que usa la clave del lector.

**Qué puede hacer cada rol.**

| Rol / cuenta | Puede |
|---|---|
| Personal | Todo |
| Administrador del terreno | Gestionar viviendas, puntos, credenciales, personas y trabajadores de **sus** terrenos; aprobar y bloquear; ver el historial de sus terrenos; cambiar y ajustar la duración de las invitaciones; revocar invitaciones de su terreno |
| Propietario administrador | Asignar personas y entregar llaves en **su** vivienda, solo para los accesos que él mismo tiene; invitar por QR a esos accesos; revocar sus invitaciones; ver su historial y el de quienes incorporó |
| Propietario, arrendatario, residente, invitado | Ver sus viviendas, sus accesos y su historial; no invitan |
| Trabajador | Ver el terreno y los puntos que tiene permitidos, y su historial; no invita |
| Operador | Consultar los maestros de su terreno (personas, viviendas, puntos, credenciales); no modificar (**403**) |

**Cómo se impide ver o modificar información ajena.** Cada ViewSet declara una política de `config/permisos.py` y aplica su lógica en dos lugares:

- `limitar_alcance` limita el queryset al alcance del usuario **antes** de filtrar, ordenar y paginar. Por eso un listado nunca muestra registros de otros terrenos o viviendas, aunque se use un filtro (evidencia [[ev:alcance]]).
- En el detalle y en las modificaciones, la política revisa el objeto y responde **403** cuando corresponde.

Además, la autoridad se comprueba por terreno, vivienda **y acceso**. Administrar una vivienda no da acceso al historial completo del terreno.

## 7. Reglas de negocio e invitaciones temporales

**Asignaciones y autorizaciones.**

- El administrador del terreno puede incorporar personas a cualquier vivienda de su terreno, y también trabajadores.
- El propietario administrador solo puede incorporar personas a su vivienda, y solo con los accesos que él tiene.
- Se rechazan con **400**, sin alterar la base:
  - una persona que ya está asignada,
  - un rol que no corresponde al ámbito,
  - un acceso de otra vivienda,
  - una fecha de término anterior a la de inicio.

**Identificación en cada medio.**

| Medio | Quién se identifica | Cómo |
|---|---|---|
| UID | El titular de la credencial | El lector se autentica con su clave; el UID identifica la credencial y a su titular; el acceso es el del lector |
| Móvil | La persona del JWT | `request.user` → Persona; `{"acceso": id}`. La cercanía se simula: si la app informa `distancia_m` > 50 m, el intento se deniega |
| QR | El invitado de la invitación | El código (64 caracteres hexadecimales aleatorios) funciona como credencial; no requiere cuenta |

El campo `medio` lo decide el servidor según la ruta. Si el cliente lo envía, la respuesta es **400**.

**Condiciones de permiso.** Se permite el acceso cuando se cumplen todas estas condiciones:

- La credencial está activa (solo UID).
- La persona está activa.
- El acceso está habilitado.
- Existe una autorización **vigente**: activa y con la fecha actual dentro de su período.
- Esa autorización **incluye ese acceso**.

Si no se cumplen, el intento queda denegado con uno de estos motivos:

- "Credencial desconocida"
- "Credencial bloqueada"
- "Titular desactivado"
- "Punto de acceso no autorizado"
- "Autorización vencida o revocada"
- "Sin autorización en este terreno"
- "Punto de acceso deshabilitado"
- "Fuera del rango de cercanía"

**Invitaciones QR.**

1. **Creación** (`POST /api/invitaciones/`, con JWT). El solicitante tiene que poder autorizar ese acceso: debe ser propietario administrador vigente con ese acceso, o administrador del terreno. El servidor genera el código, toma la duración del terreno (30 minutos por defecto), calcula `vence_en = emitida_en + duración` y devuelve `link_qr` y `codigo_qr`. El cliente no puede imponer la duración (**400**). Solo el solicitante y el administrador ven el código o la imagen; conocer el id no basta (**403**).
2. **Canje** (`POST /api/accesos/invitacion/`, público). El servidor revisa el código, el acceso, la revocación, el uso, el vencimiento, el acceso habilitado y que el solicitante siga autorizando. Probar otra puerta deja el intento denegado y **no consume** la invitación.
3. **Un solo uso.** Dentro de `transaction.atomic()` se ejecuta `UPDATE … SET estado='utilizada' WHERE id=… AND estado='vigente' AND vence_en > ahora`. La base de datos garantiza que solo una petición actualiza la fila; las demás quedan "Invitación ya utilizada". El consumo y el intento se guardan en la misma transacción. La prueba `docs/prueba_canje_simultaneo.py` lanza N canjes simultáneos y obtiene exactamente 1 permitido.
4. **Duración.**
   - El administrador cambia la duración predeterminada del terreno. Ese cambio afecta solo las invitaciones **nuevas** (evidencias [[ev:predeterminada]] y [[ev:inv_45]]).
   - El administrador también puede ajustar una invitación vigente. El vencimiento se recalcula **desde la misma emisión**, y el QR original queda con el vencimiento nuevo, porque el servidor lo consulta al canjear.
   - Los límites son de 1 a 1440 minutos.
   - Cada cambio queda en `AjusteDuracion`: quién, cuándo, el valor anterior y el nuevo.
   - Una invitación utilizada, revocada o vencida no se reactiva (**400**).
5. **Revocación.** La puede hacer el solicitante de su propia invitación o el administrador del terreno.
6. **Historial.** El canje guarda la invitación, el invitado y el solicitante, pero **nunca el código**. Un código desconocido también queda como intento denegado, sin persona.

Las evidencias [[ev:uid_ok]] a [[ev:auditoria]] del anexo muestran ejemplos de operaciones permitidas y rechazadas.

## 8. Paginación, ordenamiento y filtros

**Paginación.** Todas las colecciones responden `{"count", "next", "previous", "results"}`.

| Parámetro | Uso | Valor por defecto |
|---|---|---|
| `?page=N` | Página | 1 |
| `?page_size=N` | Registros por página | 10, con un máximo de 100 |

El detalle, `/api/info/` y las respuestas de las operaciones devuelven un objeto.

**Ordenamiento.**

- `?ordering=campo` ordena de forma ascendente y `?ordering=-campo` de forma descendente. Se pueden combinar varios campos separados por coma.
- Siempre se agrega `id` como **desempate estable**, en la misma dirección que el primer campo.
- Un atributo no permitido responde **400** con la lista de los válidos.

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

**Filtros.**

| Listado | Filtros | Por qué |
|---|---|---|
| personas | `buscar`, `activo` | Encontrar a alguien y ver las cuentas pendientes de aprobación |
| terrenos | `buscar`, `administrador`, `activo` | Ver los terrenos de un administrador |
| viviendas | `tipo`, `terreno` | Separar casas de departamentos |
| puntos-acceso | `terreno`, `tipo`, `ambito`, `buscar` | Distinguir entradas, halls y puertas |
| asignaciones | `vivienda`, `persona`, `rol`, `activa` | Revisar quién vive dónde |
| intentos-acceso | `persona`, `acceso`, `terreno`, `resultado`, `medio`, `desde`, `hasta` | Auditar intentos (un valor mal escrito responde 400) |
| credenciales | `persona`, `estado`, `uid` | Encontrar una tarjeta o las bloqueadas |
| invitaciones | `estado` (incluye `vencida`), `acceso` | Ver cuáles siguen sirviendo |
| ajustes-duracion | `terreno`, `invitacion` | Auditar los cambios |

Ejemplos de consultas:

- `/api/intentos-acceso/?page=2` (evidencia [[ev:historial_p2]])
- `/api/terrenos/?ordering=nombre` y `?ordering=-nombre` (evidencias [[ev:orden_asc]] y [[ev:orden_desc]])
- `/api/intentos-acceso/?medio=qr&resultado=denegado`
- `/api/invitaciones/?estado=vigente`

**Orden de aplicación:** permisos → filtros → orden → paginación.

## 9. Validaciones y manejo de errores

**Validaciones implementadas.**

- UID de credencial único (sin distinguir mayúsculas) y en hexadecimal.
- RUT, email, código de terreno y código de vivienda únicos.
- Nombres de al menos 3 caracteres.
- Estados dentro de los valores permitidos.
- Asociaciones existentes y del mismo terreno: vivienda, edificio y accesos.
- Una casa sin edificio y un departamento con edificio (CHECK).
- Un acceso es de un edificio o de una vivienda, no de ambos (CHECK).
- `fecha_fin ≥ fecha_inicio` (CHECK).
- Duración entera y positiva, entre 1 y 1440.
- `vence_en > emitida_en` (CHECK).
- Una persona no puede tener dos asignaciones a la misma vivienda.
- El cliente no envía los campos que decide el servidor: `medio`, `resultado`, `duracion_minutos`, `codigo`.

**Errores en JSON.** Dentro de la API, DRF responde los errores en JSON. Con `DEBUG=False`, los `handler404/400/403/500` de `config/errores.py` también devuelven JSON para las rutas que no existen.

| Código | Ejemplo |
|---|---|
| 400 | `{"nombre": ["Debe tener al menos 3 caracteres."]}` · `{"uid": ["Ya existe una credencial con este UID."]}` (evidencias [[ev:uid_repetido]] y [[ev:nombre_corto]]) |
| 401 | `{"detail": "Las credenciales de autenticación no se proveyeron."}` (evidencias [[ev:sin_token]] y [[ev:movil_401]]) |
| 403 | `{"detail": "No tienes permiso para realizar esta acción sobre este recurso."}` (evidencia [[ev:403]]) |
| 404 objeto | `GET /api/terrenos/99999/` → `{"detail": "No encontrado."}` (evidencia [[ev:404_objeto]]) |
| 404 ruta | `GET /api/no-existe/` → `{"detail": "La ruta /api/no-existe/ no existe."}` (evidencia [[ev:404_ruta]]) |

**Error de la solicitud frente a un intento denegado.** Si a la solicitud le falta autenticación, el cuerpo es inválido o el acceso no existe, la respuesta es **401, 400 o 404** y **no** se guarda ningún intento. Esos casos no son parte de las seis pruebas del negocio. En cambio, una solicitud válida siempre responde **201**: crea un intento y su `resultado` puede ser `permitido` o `denegado`, con el motivo (evidencias [[ev:uid_ok]] a [[ev:qr_reuso]]).

## 10. Pruebas de funcionamiento desde AWS

[PENDIENTE: regenerar con `python docs/informe/capturar_evidencias.py --base https://<dominio> --sufijo-lectores <CLAVE_LECTORES>` y `python docs/informe/generar_informe.py`. Mientras tanto, el anexo muestra las evidencias locales.]

El anexo contiene las **seis pruebas obligatorias**, cada una con solicitud, respuesta y registro persistido:

| Medio | Permitido | Denegado |
|---|---|---|
| UID | Evidencia [[ev:uid_ok]]: tarjeta activa de Ana en Peatonal Norte | Evidencia [[ev:uid_bloqueada]]: tarjeta bloqueada · Evidencia [[ev:uid_sin_permiso]]: titular sin permiso |
| Móvil | Evidencia [[ev:movil_ok]]: Ema en la Puerta Casa 7 | Evidencia [[ev:movil_no]]: Ema en el Portón Principal |
| QR | Evidencia [[ev:qr_ok]]: invitación vigente | Evidencia [[ev:qr_reuso]]: segundo canje del mismo código |

El anexo también incluye:

- CRUD completo de un maestro (puntos de acceso) y consulta de los otros ([[ev:crud_crear]]–[[ev:edificios]]);
- asignación de una persona a una vivienda con sus rechazos ([[ev:asignar]]–[[ev:asignar_revocar]]), registro con aprobación ([[ev:registro]]–[[ev:activar]]) y llave ([[ev:llave]]);
- trabajador sin vivienda (evidencias [[ev:trab_uid]] y [[ev:trab_movil]]);
- puerta distinta sin consumo (evidencias [[ev:qr_otra_puerta]] y [[ev:qr_puerta_ok]]);
- código desconocido ([[ev:qr_desconocido]]);
- revocada ([[ev:inv3]]–[[ev:qr_revocada]]);
- vencida ([[ev:qr_vencida]]);
- ajuste autorizado y rechazado de la duración ([[ev:inv4]]–[[ev:auditoria]]);
- historial, paginación y orden ([[ev:historial_p1]]–[[ev:alcance]]);
- validaciones y permisos ([[ev:movil_401]]–[[ev:404_acceso]]).

Las contraseñas, los tokens, las claves de lector y los códigos QR aparecen como «oculto». Al terminar, el script revoca las invitaciones que quedaron vigentes, para que no quede ningún código activo.

## 11. Despliegue y configuración en AWS

| Elemento | Valor |
|---|---|
| IP elástica | [PENDIENTE] |
| URL HTTPS | [PENDIENTE: https://IP-con-guiones.sslip.io] |
| Servicios | EC2 (Amazon Linux 2023, t3.micro), IP elástica, security group 22/80/443 |
| Software | nginx (HTTPS con Let's Encrypt), gunicorn (servicio systemd), Python 3.13, MariaDB 10.11 local |

El paso a paso está en `docs/despliegue_aws.md`, y los archivos de configuración están en `despliegue/` (`smartconnect.service` y `nginx_smartconnect.conf`).

**Configuración.** Las variables se leen del archivo `.env`, que no se sube al repositorio. `.env.example` documenta cada variable sin secretos. En el servidor se usan estos valores:

- `DEBUG=False`
- `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` con el dominio
- `DB_ENGINE=mysql`, con el usuario `smartconnect`, que solo tiene permisos sobre su base y conexión local
- `NUM_PROXIES=1`, para que el límite de canjes use la IP real que agrega nginx
- `HTTPS=True`, que activa la redirección y HSTS
- `CLAVE_PRUEBA` y `CLAVE_LECTORES` propias del servidor

`python manage.py check --deploy` termina sin problemas.

[PENDIENTE: capturas de `/api/info/`, del login JWT, de una ruta protegida con y sin token, y de una operación del negocio desde la URL pública (o las evidencias [[ev:info]] a [[ev:token_malo]] del anexo generado contra AWS).]

## 12. Repositorio y aportes

**Repositorio:** https://github.com/yuudhar/smartconnect · commit entregado: [PENDIENTE: hash]

[PENDIENTE: confirmar con el equipo]

| Integrante | Aportes del cierre |
|---|---|
| Matias Cavieres | Fase A (información, paginación, orden, errores, `.env`); Fase C (lector UID, credenciales, rol operador); Fase D (invitaciones QR, duración y auditoría); Fase F (despliegue en AWS); README, colección e informe |
| Matias Quiroz | Fase B (medios uid/movil/qr y acceso móvil); Fase E (semillas del cierre); diagrama ER v7 y modelo físico |

Cada fase se desarrolló en una rama propia y se integró con un Pull Request revisado por el compañero. [PENDIENTE: capturas de la lista de PR y del historial de commits.]

**Instalación local:**

```bash
git clone https://github.com/yuudhar/smartconnect.git && cd smartconnect
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # completar SECRET_KEY; en local DEBUG=True
python manage.py migrate
python manage.py cargar_datos --reset                    # datos del documento + lectores UID
python manage.py semillas                                # ~100 registros por maestro (no duplica)
python manage.py test                                    # 201 pruebas automáticas
python manage.py runserver
```

## 13. Limitaciones y correcciones

**Completo:**

- Los cuatro CRUD.
- JWT con renovación.
- Permisos por terreno, vivienda y acceso.
- Asignaciones y llaves.
- Registro con aprobación.
- Los tres medios de acceso, con sus casos permitidos y denegados.
- Invitaciones QR de un solo uso, con duración configurable y auditada.
- Historial con paginación, ordenamiento y filtros.
- Semillas reproducibles.
- Errores en JSON.
- Despliegue en AWS con HTTPS.

**Correcciones durante el cierre:**

- Los medios `rfid` y `app` se migraron a `uid` y `movil`, con una migración de datos que conserva el historial.
- Las listas pasaron a respuestas paginadas.
- El JSON de datos iniciales se actualizó con los medios nuevos, el rol operador y los lectores.
- La imagen QR negociaba mal el formato (`Accept: image/png` daba 406) y ahora responde PNG.
- El límite de canjes ahora usa la IP real detrás de nginx, sin confiar en encabezados inventados.
- Se quitó el backend de correo de desarrollo en producción, que `check --deploy` marcaba como error.

**Limitaciones:**

- La apertura física, el lector UID, la cercanía del móvil y el lector QR son **simulados**. `AperturaDispositivo` queda prevista para una integración real.
- No hay recuperación de contraseña: está fuera del alcance.
- La duración de una invitación se ajusta solo mientras está vigente.
- El límite de canjes cuenta por IP: varios invitados detrás de la misma red comparten el límite.
- La prueba con hilos que verifica el canje simultáneo dentro de la suite automática solo corre con MariaDB. Con SQLite, la carrera se verifica con `docs/prueba_canje_simultaneo.py` contra el servidor.

[PENDIENTE: agregar los problemas encontrados en el despliegue, si los hubo.]

<div class="salto"></div>

## Anexo · Evidencias

<!-- EVIDENCIAS -->
