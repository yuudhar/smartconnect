# Guía de pruebas por usuario (Apidog)

Cómo revisar a mano, cuenta por cuenta, que el **JWT identifica** y los **permisos deciden**.

> Ábrela en VS Code (`Ctrl + Shift + V`) o en GitHub. No la guardes desde LibreOffice: la convierte a otro formato.

## Antes de empezar

```bash
python manage.py cargar_datos --reset     # datos base: deja los id siempre iguales
python manage.py semillas                 # opcional: ~100 registros demo por tabla (se puede repetir)
python manage.py runserver
```

1. Login: `POST http://127.0.0.1:8000/api/token/` con `{"username": "<usuario>", "password": "Hola132!"}` → **200** con `access` y `refresh`.
2. En cada petición: pestaña **Auth → Bearer Token** y pegar el `access` (sin comillas).
3. Las URL terminan en **`/`**. Sin la barra, Django redirige (301) y la redirección llega **sin token** → 401 "Las credenciales de autenticación no se proveyeron".
4. El `access` dura 30 minutos. Si empieza a dar 401, hacer login otra vez (o `POST /api/token/refresh/` con el `refresh`).
5. Sin token, cualquier ruta de la API responde **401**.

## Cuentas base (clave de todas: `Hola132!`)

| Usuario | Persona | Quién es |
|---|---|---|
| `admin` | — | Personal de SmartConnect (superusuario de Django). Ve y hace todo. También entra a `/admin/`. No tiene persona, así que no usa accesos |
| `carlos` | 1 | Administrador de **los dos terrenos** (Los Robles y El Bosque) |
| `ana` | 2 | Propietaria administradora de **A-101** y **A-102** (Los Robles) |
| `benja` | 3 | Arrendatario de A-101 **y** propietario administrador de la **Casa 3** (El Bosque) |
| `sofi` | 4 | Trabajadora de Los Robles, sin vivienda |
| `pedro` | 5 | Propietario administrador de la **Casa 7** (El Bosque) |
| `ema` | 6 | Residente de la Casa 7 (hija de Pedro) |
| `vale` | 7 | Propietaria administradora de **B-201** (Los Robles) |
| `lucas` | 8 | Arriendo **vencido** en B-201 |

Ids de apoyo: viviendas `1` A-101 · `2` A-102 · `3` B-201 · `4` Casa 7 · `5` Casa 3. Terrenos `1` Los Robles · `2` El Bosque. Puntos `1` Peatonal Norte · `2` Reja Vehicular · `3` Portón Sur · `4` Hall Torre A · `5` Hall Torre B · `6` Puerta A-101 · `7` Puerta A-102 · `8` Portón Principal · `9` Peatonal El Bosque · `10` Puerta Casa 7.

## Cuentas de las semillas (después de `python manage.py semillas`)

| Usuario | Quién es |
|---|---|
| `residente.demo` | Residente de `D001-T1-101` (TR-D001). Solo tiene el **Acceso Principal D001** (`1001`) |
| `trabajador.demo` | Trabajador de TR-D001, **sin vivienda**. Tiene el Acceso Principal (`1001`) y el **Portón de Servicio D001** (`1101`) |
| `sinpermiso.demo` | Cuenta con persona pero **sin ninguna autorización** |
| `admin.demo01` … `admin.demo10` | Cada uno administra 10 terrenos demo (`admin.demo01`: TR-D001 a TR-D010, ids `1001`–`1010`) |

Los ids demo parten en `1001` (terrenos, viviendas, puntos y personas) para no chocar con los datos base.

---

## Intentos de acceso (clase 4)

`POST /api/intentos-acceso/` con `{"acceso": <id del punto>}` (opcional `"sentido": "salida"`). La persona sale del token; la fecha, el resultado y el motivo los pone el servidor. **Siempre responde 201 si el intento se registró**, sea permitido o denegado.

| Usuario | Body | Debe dar |
|---|---|---|
| `ema` | `{"acceso": 10}` (Puerta Casa 7) | **201**, `permitido`, motivo `Autorización vigente: residente` |
| `ema` | `{"acceso": 8}` (Portón Principal, no lo tiene) | **201**, `denegado`, motivo `Punto de acceso no autorizado` |
| `sofi` | `{"acceso": 4}` (Hall Torre A) | **201**, `permitido`, `vivienda: null`, rol `trabajador` |
| `lucas` | `{"acceso": 1}` | **201**, `denegado`, `Autorización vencida o revocada` |
| `pedro` | `{"acceso": 1}` (otro terreno) | **201**, `denegado`, `Sin autorización en este terreno` |
| `ema` | `{}` | **400**: falta `acceso` |
| `ema` | `{"acceso": 9999}` | **404**: el acceso no existe |
| `ema` | `{"acceso": 8, "resultado": "permitido"}` | **400**: el resultado lo decide el servidor (igual con `persona` o `fecha`) |
| `admin` | `{"acceso": 1}` | **403**: la cuenta no está vinculada a una persona |
| sin token | `{"acceso": 1}` | **401** |
| `residente.demo` | `{"acceso": 1001}` / `{"acceso": 1101}` | **201** `permitido` / **201** `denegado` |
| `trabajador.demo` | `{"acceso": 1101}` | **201**, `permitido`, `vivienda: null` |
| `sinpermiso.demo` | `{"acceso": 1001}` | **201**, `denegado`, `Sin autorización en este terreno` |

`PUT`, `PATCH` y `DELETE` sobre `/api/intentos-acceso/{id}/` → **405** para todos: el historial no se altera.

## Historial: `GET /api/intentos-acceso/`

Responde paginado (10 por página): `{"count": 16, "next": ".../?page=2", "previous": null, "results": [...]}`, del más reciente al más antiguo (el id desempata). Filtros: `?persona=`, `?acceso=`, `?resultado=permitido|denegado`, `?desde=AAAA-MM-DD`, `?hasta=AAAA-MM-DD`, `?terreno=`, `?autorizacion=`. Página: `?page=2`, `?page_size=25` (máx. 100).

| Usuario | URL | Debe dar |
|---|---|---|
| `ema` | `/api/intentos-acceso/` | **200**: solo sus intentos |
| `ema` | `/api/intentos-acceso/?persona=4` | **200**, `count: 0`: filtrar por otra persona no amplía su alcance |
| `ana` | `/api/intentos-acceso/` | **200**: lo suyo y lo de Benja (a quien ella dio acceso). No ve a Sofía ni a Lucas: ser propietaria no da todo el historial del terreno |
| `carlos` | `/api/intentos-acceso/` | **200**: 10 resultados y `next` con la página 2 |
| `carlos` | `/api/intentos-acceso/?page=2` | **200**: el resto, con `previous` |
| `carlos` | `/api/intentos-acceso/?resultado=denegado&acceso=1` | **200**: solo denegados del Peatonal Norte |
| `carlos` | `/api/intentos-acceso/?desde=2026-01-01&hasta=2030-12-31` | **200**: rango de fechas |
| `carlos` | `/api/intentos-acceso/?desde=ayer` | **400**: formato de fecha |
| `admin.demo01` | `/api/intentos-acceso/` | **200**: más de 100 intentos de sus terrenos, en varias páginas |
| `admin.demo01` | `/api/intentos-acceso/?terreno=1001&resultado=denegado&desde=2026-11-01&hasta=2026-11-30` | **200**: denegados de TR-D001 en noviembre |
| `admin.demo02` | `/api/intentos-acceso/?terreno=1001` | **200**, `count: 0`: no es su terreno |

---

## ana · propietaria administradora

### Viviendas
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/viviendas/` | — | **200**: A-101 y A-102 |
| GET | `/api/viviendas/1/` | — | **200** |
| GET | `/api/viviendas/3/` | — | **403** (B-201 es de Vale) |
| POST | `/api/viviendas/` | `{"codigo":"LR-A-103","tipo":"departamento","numero":"103","terreno":1,"edificio":1}` | **403** (solo el administrador del terreno) |
| PATCH | `/api/viviendas/1/` | `{"activa": false}` | **403** |
| DELETE | `/api/viviendas/1/` | — | **403** |

### Terrenos, edificios y puntos de acceso
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/terrenos/` | — | **200**: solo Los Robles |
| GET | `/api/terrenos/2/` | — | **403** |
| PATCH | `/api/terrenos/1/` | `{"nombre":"X"}` | **403** |
| GET | `/api/edificios/` | — | **200**: Torre A y Torre B |
| GET | `/api/puntos-acceso/` | — | **200**: sus 6 puntos (1, 2, 3, 4, 6, 7) |
| GET | `/api/puntos-acceso/5/` | — | **403** (Hall Torre B) |
| PATCH | `/api/puntos-acceso/1/` | `{"activo": false}` | **403** |

### Personas
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/personas/` | — | **200**: Ana y Benja (su arrendatario) |
| GET | `/api/personas/2/` | — | **200** |
| GET | `/api/personas/1/` | — | **403** (Carlos) |
| PATCH | `/api/personas/2/` | `{"telefono":"+56 9 1234 5678"}` | **200** |
| PATCH | `/api/personas/2/` | `{"rut":"18765432-7"}` | **403** |
| PATCH | `/api/personas/3/` | `{"telefono":"1"}` | **403** |
| POST | `/api/personas/` | `{"rut":"18765432-7","nombres":"Marta","apellidos":"Lillo","email":"marta@smartconnect.test"}` | **201** |
| DELETE | `/api/personas/3/` | — | **403** |

### Asignaciones, llaves e historial
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/asignaciones/` | — | **200**: las de A-101 y A-102 |
| POST | `/api/asignaciones/` | `{"persona":8,"vivienda":2,"rol":"residente","puntos_acceso":[1,7]}` | **201** |
| POST | (la misma otra vez) | — | **400** (duplicada) |
| POST | `/api/asignaciones/` | `{"persona":8,"vivienda":3,"rol":"residente"}` | **403** |
| POST | `/api/asignaciones/{id}/revocar/` | — | **200**, `activa: false` |
| POST | `/api/llaves/` | `{"vivienda":1,"username":"rosa","password":"Hola132!","rut":"15111222-6","nombres":"Rosa","apellidos":"Campos","email":"rosa@smartconnect.test"}` | **201**, rol `invitado` |
| POST | `/api/llaves/` | (lo mismo con `"vivienda":3`) | **403** |
| GET | `/api/llaves/` | — | **200** |
| GET | `/api/intentos-acceso/` | — | **200**: lo suyo y lo de Benja |

---

## admin · personal de SmartConnect
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/viviendas/` | — | **200**: todas (5 base, más 100 si cargaste las semillas) |
| POST | `/api/terrenos/` | `{"codigo":"TR-PINOS","nombre":"Los Pinos","direccion":"Av. 1","administrador":1}` | **201** (solo el personal crea terrenos) |
| DELETE | `/api/personas/8/` | — | **409**: tiene historial (permiso sí tiene) |

## carlos · administrador de los dos terrenos
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/viviendas/` | — | **200**: las 5 de sus terrenos |
| POST | `/api/viviendas/` | `{"codigo":"LR-A-103","tipo":"departamento","numero":"103","terreno":1,"edificio":1}` | **201** |
| PATCH | `/api/terrenos/1/` | `{"nombre":"Condominio Los Robles II"}` | **200** |
| POST | `/api/terrenos/` | (cualquiera) | **403** (solo el personal) |
| POST | `/api/asignaciones/` | `{"persona":8,"vivienda":2,"rol":"residente"}` | **403**: administrar el terreno no es administrar la vivienda |
| GET | `/api/personas/?activo=false` | — | **200**: registros pendientes de sus terrenos |
| POST | `/api/personas/6/desactivar/` | — | **200** (Ema; luego `/activar/` la devuelve) |

## benja · arrendatario en un terreno, dueño en el otro
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/viviendas/` | — | **200**: A-101 y Casa 3 |
| POST | `/api/asignaciones/` | `{"persona":1,"vivienda":5,"rol":"residente","puntos_acceso":[9]}` | **201**: en la Casa 3 manda él |
| POST | `/api/asignaciones/` | (lo mismo con `"vivienda":1`) | **403**: en A-101 solo arrienda |
| POST | `/api/llaves/` | (con `"vivienda":1`) | **403** |

## pedro · propietario de la Casa 7
| Método | URL | Debe dar |
|---|---|---|
| GET | `/api/viviendas/` | **200**: solo la Casa 7 |
| GET | `/api/viviendas/1/` | **403** |
| GET | `/api/terrenos/1/` | **403** |
| GET | `/api/intentos-acceso/` | **200**: lo suyo y lo de Ema |

## ema · residente
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/personas/` | — | **200**: solo ella |
| PATCH | `/api/personas/6/` | `{"telefono":"+56 9 1212 1212"}` | **200** |
| PATCH | `/api/personas/6/` | `{"rut":"18765432-7"}` | **403** |
| POST | `/api/personas/` | (cualquiera) | **403** |
| POST | `/api/llaves/` | (cualquiera) | **403** |

## sofi · trabajadora
| Método | URL | Body | Debe dar |
|---|---|---|---|
| GET | `/api/viviendas/` | — | **200**, `[]` |
| GET | `/api/terrenos/` | — | **200**: Los Robles |
| GET | `/api/puntos-acceso/` | — | **200**: Peatonal Norte, Hall Torre A y Hall Torre B |
| PATCH | `/api/puntos-acceso/1/` | `{"activo": false}` | **403** |

## lucas · arriendo vencido
| Método | URL | Debe dar |
|---|---|---|
| GET | `/api/viviendas/` | **200**, `[]` (lo vencido no da alcance) |
| GET | `/api/asignaciones/` | **200**: su asignación con `vigente: false` |

## vale · propietaria de B-201
| Método | URL | Debe dar |
|---|---|---|
| GET | `/api/viviendas/` | **200**: solo B-201 |
| GET | `/api/llaves/` | **200**, `[]` (no ve las de Ana) |

---

Las pruebas de cada cuenta se pueden hacer en cualquier orden después de `cargar_datos --reset`. Las de Ana crean a Marta y a Rosa; si después quieres repetirlas, vuelve a correr el reset.

## Cuentas que aparecen al correr la colección

- `marta`: se registra en la carpeta **H** (arrendataria de A-102) y la aprueba Carlos.
- `rosa`: la llave que entrega Ana en la carpeta **I**; al final queda revocada.

Las dos usan `Hola132!`. `cargar_datos --reset` las borra.

## Para la defensa

- Clase 4: carpeta **K** (con los datos base) y **L** (después de `semillas`): residente permitido, residente sin permiso denegado, trabajador sin vivienda permitido, sin token 401, historial limitado, filtros y dos páginas.
- Permisos: **carlos + benja + ema** (administrador de terreno, una persona con un rol distinto en cada terreno y una residente que solo ve lo suyo).
- Bloqueo con token: carpeta **J** (Carlos bloquea a Ana y el mismo token de Ana pasa a dar 401).
