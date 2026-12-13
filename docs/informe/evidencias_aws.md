Evidencias capturadas el 13-12-2026 00:36 (-0300) contra `https://52-73-23-163.sslip.io` con `docs/informe/capturar_evidencias.py`. 68 de 68 respuestas con el código esperado. Contraseñas, tokens, claves de lector y códigos QR aparecen como «oculto».


### Información del proyecto y JWT

**1. Información del proyecto (pública)** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/info/` · sin autenticación

Respuesta: **HTTP 200** (esperado 200)

```json
{"autor": ["Matías Cavieres Mora", "Matías Quiroz Nuñez"], "asignatura": "Programación Back End", "proyecto": "SmartConnect", "descripcion": "API REST para administrar terrenos residenciales, viviendas, personas y puntos de acceso, con login JWT, permisos por terreno y vivienda, ingreso por UID, móvil o invitación QR e historial de intentos de acceso. La apertura física es simulada.", "version": "1.0"}
```

**2. Login: obtener el JWT** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/token/` · sin autenticación

```json
{"username": "ana", "password": "«oculto»"}
```

Respuesta: **HTTP 200** (esperado 200)

```json
{"refresh": "«oculto»", "access": "«oculto»"}
```

**3. Renovar el access con el refresh** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/token/refresh/` · sin autenticación

```json
{"refresh": "«oculto»"}
```

Respuesta: **HTTP 200** (esperado 200)

```json
{"access": "«oculto»"}
```

**4. Ruta protegida con token** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/terrenos/` · `Authorization: Bearer «token de ana»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 1, "next": null, "previous": null, "results": [{"id": 1, "codigo": "TR-ROBLES", "nombre": "Condominio Los Robles", "direccion": "Av. Los Robles 1500, Ñuñoa", "administrador": 1, "administrador_nombre": "Carlos Muñoz Herrera", "latitud": "-33.456900", "longitud": "-70.597800", "activo": true, "creado_en": "2026-12-13T00:35:06.130031-03:00", "edificios": ["Torre A", "Torre B"], "total_viviendas": 3, "total_puntos_acceso": 7, "duracion_invitacion_minutos": 30}]}
```

**5. Ruta protegida sin token → 401** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/terrenos/` · sin autenticación

Respuesta: **HTTP 401** (esperado 401)

```json
{"detail": "Las credenciales de autenticación no se proveyeron."}
```

**6. Token inválido → 401** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/terrenos/` · `Authorization: Bearer token-inventado` (valor inventado)

Respuesta: **HTTP 401** (esperado 401)

```json
{"detail": "Given token not valid for any token type", "code": "token_not_valid", "messages": [{"token_class": "AccessToken", "token_type": "access", "message": "Token is invalid"}]}
```


### Maestros y operación

CRUD completo de un maestro (puntos de acceso), consulta de edificios, asignación de una persona a una vivienda, registro con aprobación y llave del propietario.

**7. CRUD · crear un punto de acceso (administrador del terreno)** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/puntos-acceso/` · `Authorization: Bearer «token de carlos»`

```json
{"nombre": "Portón Oeste", "tipo": "vehicular", "terreno": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 1102, "nombre": "Portón Oeste", "tipo": "vehicular", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "edificio": null, "edificio_nombre": null, "vivienda": null, "vivienda_codigo": null, "ambito": "terreno", "latitud": null, "longitud": null, "activo": true, "personas_autorizadas": []}
```

**8. CRUD · detalle del punto creado** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/puntos-acceso/1102/` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 1102, "nombre": "Portón Oeste", "tipo": "vehicular", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "edificio": null, "edificio_nombre": null, "vivienda": null, "vivienda_codigo": null, "ambito": "terreno", "latitud": null, "longitud": null, "activo": true, "personas_autorizadas": []}
```

**9. CRUD · modificar el punto (PATCH)** ✔

Solicitud: `PATCH https://52-73-23-163.sslip.io/api/puntos-acceso/1102/` · `Authorization: Bearer «token de carlos»`

```json
{"nombre": "Portón Poniente"}
```

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 1102, "nombre": "Portón Poniente", "tipo": "vehicular", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "edificio": null, "vivienda": null, "ambito": "terreno", "latitud": null, "longitud": null, "activo": true, "personas_autorizadas": []}
```

**10. CRUD · eliminar el punto** ✔

Solicitud: `DELETE https://52-73-23-163.sslip.io/api/puntos-acceso/1102/` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 204** (esperado 204)

**11. CRUD · el punto eliminado ya no existe → 404** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/puntos-acceso/1102/` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 404** (esperado 404)

```json
{"detail": "No PuntoAcceso matches the given query."}
```

**12. Los otros maestros disponibles: personas** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/personas/?page_size=3` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 8, "next": "https://52-73-23-163.sslip.io/api/personas/?page=2&page_size=3", "previous": null, "results": [{"id": 1, "rut": "11.222.333-9", "nombres": "Carlos", "apellidos": "Muñoz Herrera", "email": "carlos@smartconnect.test", "telefono": "+56 9 1111 1111", "activo": true, "documento_verificado": true, "username": "carlos", "creado_en": "2026-12-13T00:35:06.113916-03:00", "vinculos": []}, {"id": 2, "rut": "12.345.678-5", "nombres": "Ana", "apellidos": "Rojas Pinto", "email": "ana@smartconnect.test", "telefono": "+56 9 2222 2222", "activo": true, "documento_verificado": true, "username": "ana", "creado_en": "2026-12-13T00:35:06.116159-03:00", "vinculos": [{"rol": "propietario_admin", "terreno": "Condominio Los Robles", "vivienda": "LR-A-101", "vigente": true, "pendiente": false}, {"rol": "propietario_admin", "terreno": "Condominio Los Robles", "vivienda": "LR-A-102", "vigente": true, "pendiente": false}]}, {"id": 3, "rut": "19.876.543-0", "nombres": "Benjamín", "apellidos": "Soto Lagos", "email": "benja@smartconnect.test", "telefono": "+56 9 3333 3333", "activo": true, "documento_verificado": true, "username": "benja", "creado_en": "2026-12-13T00:35:06.118137-03:00", "vinculos": [{"rol": "arrendatario", "terreno": "Condominio Los Robles", "vivienda": "LR-A-101", "vigente": true, "pendiente": false}, {"rol": "propietario_admin", "terreno": "Condominio El Bosque", "vivienda": "EB-C-03", "vigente": true, "pendiente": false}]}]}
```

**13. Los otros maestros disponibles: viviendas** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/viviendas/?page_size=3` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 5, "next": "https://52-73-23-163.sslip.io/api/viviendas/?page=2&page_size=3", "previous": null, "results": [{"id": 1, "codigo": "LR-A-101", "tipo": "departamento", "numero": "101", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "edificio": 1, "edificio_nombre": "Torre A", "activa": true, "personas": [{"persona_id": 2, "nombre": "Ana Rojas Pinto", "rol": "propietario_admin", "vigente": true}, {"persona_id": 3, "nombre": "Benjamín Soto Lagos", "rol": "arrendatario", "vigente": true}]}, {"id": 2, "codigo": "LR-A-102", "tipo": "departamento", "numero": "102", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "edificio": 1, "edificio_nombre": "Torre A", "activa": true, "personas": [{"persona_id": 2, "nombre": "Ana Rojas Pinto", "rol": "propietario_admin", "vigente": true}]}, {"id": 3, "codigo": "LR-B-201", "tipo": "departamento", "numero": "201", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "edificio": 2, "edificio_nombre": "Torre B", "activa": true, "personas": [{"persona_id": 7, "nombre": "Valentina Pérez Castro", "rol": "propietario_admin", "vigente": true}, {"persona_id": 8, "nombre": "Lucas Vera Ortiz", "rol": "arrendatario", "vigente": false}]}]}
```

**14. Edificios del terreno (solo lectura)** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/edificios/` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 2, "next": null, "previous": null, "results": [{"id": 1, "terreno": 1, "nombre": "Torre A", "pisos": 8, "activo": true}, {"id": 2, "terreno": 1, "nombre": "Torre B", "pisos": 8, "activo": true}]}
```

**15. Asignación: Ana asigna a Lucas como residente de A-102** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/asignaciones/` · `Authorization: Bearer «token de ana»`

```json
{"persona": 8, "vivienda": 2, "rol": "residente", "puntos_acceso": [1, 7]}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 113, "persona": 8, "persona_nombre": "Lucas Vera Ortiz", "vivienda": 2, "vivienda_codigo": "LR-A-102", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "rol": "residente", "otorgada_por": 2, "otorgada_por_nombre": "Ana Rojas Pinto", "fecha_inicio": "2026-12-13", "fecha_fin": null, "activa": true, "vigente": true, "puntos_acceso": [1, 7]}
```

**16. Asignación duplicada → 400 (no cambia la base)** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/asignaciones/` · `Authorization: Bearer «token de ana»`

```json
{"persona": 8, "vivienda": 2, "rol": "residente"}
```

Respuesta: **HTTP 400** (esperado 400)

```json
{"persona": ["Lucas Vera Ortiz ya está asignada a LR-A-102 como residente."]}
```

**17. Asignar en una vivienda que Ana no administra (B-201) → 403** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/asignaciones/` · `Authorization: Bearer «token de ana»`

```json
{"persona": 4, "vivienda": 3, "rol": "residente"}
```

Respuesta: **HTTP 403** (esperado 403)

```json
{"detail": "Solo el propietario administrador de esta vivienda puede asignar personas."}
```

**18. Ana revoca la asignación** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/asignaciones/113/revocar/` · `Authorization: Bearer «token de ana»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 113, "persona": 8, "persona_nombre": "Lucas Vera Ortiz", "vivienda": 2, "vivienda_codigo": "LR-A-102", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "rol": "residente", "otorgada_por": 2, "otorgada_por_nombre": "Ana Rojas Pinto", "fecha_inicio": "2026-12-13", "fecha_fin": null, "activa": false, "vigente": false, "puntos_acceso": [1, 7]}
```

**19. Registro público: Marta pide arrendar A-102 (queda pendiente)** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/registro/` · sin autenticación

```json
{"username": "marta", "password": "«oculto»", "rut": "18765432-7", "nombres": "Marta", "apellidos": "Lillo Rojas", "email": "marta@smartconnect.test", "telefono": "+56 9 8888 8888", "vivienda": "LR-A-102", "rol": "arrendatario"}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 1115, "username": "marta", "rut": "18.765.432-7", "nombres": "Marta", "apellidos": "Lillo Rojas", "email": "marta@smartconnect.test", "activo": false, "documento_verificado": false, "solicitud": {"id": 114, "vivienda": "LR-A-102", "terreno": "Condominio Los Robles", "rol": "arrendatario"}, "mensaje": "Cuenta creada y pendiente. El administrador de Condominio Los Robles debe verificar tu documento y activarla; mientras tanto no puedes iniciar sesión."}
```

**20. El administrador verifica el documento de Marta** ✔

Solicitud: `PATCH https://52-73-23-163.sslip.io/api/personas/1115/` · `Authorization: Bearer «token de carlos»`

```json
{"documento_verificado": true}
```

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 1115, "rut": "18.765.432-7", "nombres": "Marta", "apellidos": "Lillo Rojas", "email": "marta@smartconnect.test", "telefono": "+56 9 8888 8888", "activo": false, "documento_verificado": true, "username": "marta", "creado_en": "2026-12-13T00:35:39.359253-03:00", "vinculos": [{"rol": "arrendatario", "terreno": "Condominio Los Robles", "vivienda": "LR-A-102", "vigente": false, "pendiente": true}]}
```

**21. El administrador activa la cuenta de Marta** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/personas/1115/activar/` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 1115, "rut": "18.765.432-7", "nombres": "Marta", "apellidos": "Lillo Rojas", "email": "marta@smartconnect.test", "telefono": "+56 9 8888 8888", "activo": true, "documento_verificado": true, "username": "marta", "creado_en": "2026-12-13T00:35:39.359253-03:00", "vinculos": [{"rol": "arrendatario", "terreno": "Condominio Los Robles", "vivienda": "LR-A-102", "vigente": true, "pendiente": false}]}
```

**22. Llave: Ana entrega una llave de A-101 a Rosa** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/llaves/` · `Authorization: Bearer «token de ana»`

```json
{"vivienda": 1, "username": "rosa", "password": "«oculto»", "rut": "15111222-6", "nombres": "Rosa", "apellidos": "Campos Neira", "email": "rosa@smartconnect.test"}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 115, "persona": 1116, "persona_nombre": "Rosa Campos Neira", "vivienda": 1, "vivienda_codigo": "LR-A-101", "terreno": 1, "terreno_nombre": "Condominio Los Robles", "rol": "invitado", "otorgada_por": 2, "otorgada_por_nombre": "Ana Rojas Pinto", "fecha_inicio": "2026-12-13", "fecha_fin": null, "activa": true, "vigente": true, "puntos_acceso": [1, 2, 3, 4, 6], "username": "rosa"}
```


### Seis pruebas del negocio

Cada intento válido responde **201** con `permitido` o `denegado` y queda guardado; se muestra el registro leído desde el historial.

**23. UID permitido: tarjeta activa de Ana (titular autorizado) en Peatonal Norte** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/uid/` · `Authorization: Lector «clave del lector Peatonal Norte»`

```json
{"uid": "04A1B2C3D4"}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 143, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:35:43.925599-03:00", "resultado": "permitido", "motivo": "Autorización vigente: propietario_admin", "sentido": "entrada", "medio": "uid", "persona": 2, "persona_nombre": "Ana Rojas Pinto", "terreno": "Condominio Los Robles", "vivienda": "LR-A-101", "rol": "propietario_admin", "otorgada_por": null, "uid_recibido": "04A1B2C3D4", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/143/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 143, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:35:43.925599-03:00", "resultado": "permitido", "motivo": "Autorización vigente: propietario_admin", "sentido": "entrada", "medio": "uid", "persona": 2, "persona_nombre": "Ana Rojas Pinto", "terreno": "Condominio Los Robles", "vivienda": "LR-A-101", "rol": "propietario_admin", "otorgada_por": null, "uid_recibido": "04A1B2C3D4", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

**24. UID denegado: tarjeta bloqueada de Lucas** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/uid/` · `Authorization: Lector «clave del lector Peatonal Norte»`

```json
{"uid": "04A7B8C9D0"}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 144, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:35:45.665728-03:00", "resultado": "denegado", "motivo": "Credencial bloqueada", "sentido": "entrada", "medio": "uid", "persona": 8, "persona_nombre": "Lucas Vera Ortiz", "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": "04A7B8C9D0", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/144/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 144, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:35:45.665728-03:00", "resultado": "denegado", "motivo": "Credencial bloqueada", "sentido": "entrada", "medio": "uid", "persona": 8, "persona_nombre": "Lucas Vera Ortiz", "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": "04A7B8C9D0", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

**25. UID denegado: titular sin permiso (Sofía en la Puerta Casa 7)** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/uid/` · `Authorization: Lector «clave del lector Puerta Casa 7»`

```json
{"uid": "04C1D2E3F4"}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 145, "acceso": 10, "acceso_nombre": "Puerta Casa 7", "fecha": "2026-12-13T00:35:47.708154-03:00", "resultado": "denegado", "motivo": "Sin autorización en este terreno", "sentido": "entrada", "medio": "uid", "persona": 4, "persona_nombre": "Sofía Díaz Morales", "terreno": "Condominio El Bosque", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": "04C1D2E3F4", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/145/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 145, "acceso": 10, "acceso_nombre": "Puerta Casa 7", "fecha": "2026-12-13T00:35:47.708154-03:00", "resultado": "denegado", "motivo": "Sin autorización en este terreno", "sentido": "entrada", "medio": "uid", "persona": 4, "persona_nombre": "Sofía Díaz Morales", "terreno": "Condominio El Bosque", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": "04C1D2E3F4", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

**26. Móvil permitido: Ema (JWT) en la Puerta Casa 7** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/movil/` · `Authorization: Bearer «token de ema»`

```json
{"acceso": 10}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 146, "acceso": 10, "acceso_nombre": "Puerta Casa 7", "fecha": "2026-12-13T00:35:49.500590-03:00", "resultado": "permitido", "motivo": "Autorización vigente: residente", "sentido": "entrada", "medio": "movil", "persona": 6, "persona_nombre": "Ema Fuentes Araya", "terreno": "Condominio El Bosque", "vivienda": "EB-C-07", "rol": "residente", "otorgada_por": "Pedro Fuentes Vidal", "uid_recibido": null, "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/146/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 146, "acceso": 10, "acceso_nombre": "Puerta Casa 7", "fecha": "2026-12-13T00:35:49.500590-03:00", "resultado": "permitido", "motivo": "Autorización vigente: residente", "sentido": "entrada", "medio": "movil", "persona": 6, "persona_nombre": "Ema Fuentes Araya", "terreno": "Condominio El Bosque", "vivienda": "EB-C-07", "rol": "residente", "otorgada_por": "Pedro Fuentes Vidal", "uid_recibido": null, "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

**27. Móvil denegado: Ema en el Portón Principal (no es su puerta)** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/movil/` · `Authorization: Bearer «token de ema»`

```json
{"acceso": 8}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 147, "acceso": 8, "acceso_nombre": "Portón Principal", "fecha": "2026-12-13T00:35:51.089389-03:00", "resultado": "denegado", "motivo": "Punto de acceso no autorizado", "sentido": "entrada", "medio": "movil", "persona": 6, "persona_nombre": "Ema Fuentes Araya", "terreno": "Condominio El Bosque", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/147/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 147, "acceso": 8, "acceso_nombre": "Portón Principal", "fecha": "2026-12-13T00:35:51.089389-03:00", "resultado": "denegado", "motivo": "Punto de acceso no autorizado", "sentido": "entrada", "medio": "movil", "persona": 6, "persona_nombre": "Ema Fuentes Araya", "terreno": "Condominio El Bosque", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

**28. Ana (propietaria administradora) invita a Camila por Peatonal Norte** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/invitaciones/` · `Authorization: Bearer «token de ana»`

La respuesta trae `codigo_qr`; aquí se oculta.

```json
{"nombre_invitado": "Camila Soto", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 4, "nombre_invitado": "Camila Soto", "acceso": 1, "duracion_minutos": 30, "vence_en": "2026-12-13T01:05:52.930124-03:00", "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/4/qr/", "codigo_qr": "«oculto»"}
```

**29. Imagen QR de la invitación (PNG; contiene el mismo codigo_qr)** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/invitaciones/4/qr/` · `Authorization: Bearer «token de ana»`

La imagen no se incluye: contiene un código vigente en ese momento.

Encabezado `Accept: image/png`

Respuesta: **HTTP 200** (esperado 200)

`image/png`, 484 bytes

**30. QR permitido: canje público (sin JWT); la respuesta muestra quién es y quién lo invitó** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/invitacion/` · sin autenticación

```json
{"codigo_qr": "«oculto»", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"intento_id": 148, "resultado": "permitido", "motivo": "Invitación vigente", "acceso": {"id": 1, "nombre": "Peatonal Norte"}, "persona": {"nombre": "Camila Soto", "tipo": "invitado"}, "invitado_por": {"nombre": "Ana Rojas Pinto", "como": "propietario administrador de LR-A-101"}, "invitacion": {"id": 4, "emitida_en": "2026-12-13T00:35:52.930124-03:00", "vence_en": "2026-12-13T01:05:52.930124-03:00", "usada_en": "2026-12-13T00:35:54.772664-03:00", "duracion_minutos": 30, "ultimo_ajuste": null}, "invitacion_estado": "utilizada"}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/148/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 148, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:35:54.772664-03:00", "resultado": "permitido", "motivo": "Invitación vigente", "sentido": "entrada", "medio": "qr", "persona": null, "persona_nombre": null, "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": 4, "invitado": "Camila Soto", "solicitante": "Ana Rojas Pinto"}
```

**31. QR denegado: segundo canje del mismo código** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/invitacion/` · sin autenticación

```json
{"codigo_qr": "«oculto»", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"intento_id": 149, "resultado": "denegado", "motivo": "Invitación ya utilizada", "acceso": {"id": 1, "nombre": "Peatonal Norte"}}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/149/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 149, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:35:56.609579-03:00", "resultado": "denegado", "motivo": "Invitación ya utilizada", "sentido": "entrada", "medio": "qr", "persona": null, "persona_nombre": null, "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": 4, "invitado": "Camila Soto", "solicitante": "Ana Rojas Pinto"}
```

**32. Trabajadora sin vivienda (Sofía) en Hall Torre A, por UID → permitido** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/uid/` · `Authorization: Lector «clave del lector Hall Torre A»`

```json
{"uid": "04C1D2E3F4"}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 150, "acceso": 4, "acceso_nombre": "Hall Torre A", "fecha": "2026-12-13T00:35:58.456448-03:00", "resultado": "permitido", "motivo": "Autorización vigente: trabajador", "sentido": "entrada", "medio": "uid", "persona": 4, "persona_nombre": "Sofía Díaz Morales", "terreno": "Condominio Los Robles", "vivienda": null, "rol": "trabajador", "otorgada_por": "Carlos Muñoz Herrera", "uid_recibido": "04C1D2E3F4", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/150/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 150, "acceso": 4, "acceso_nombre": "Hall Torre A", "fecha": "2026-12-13T00:35:58.456448-03:00", "resultado": "permitido", "motivo": "Autorización vigente: trabajador", "sentido": "entrada", "medio": "uid", "persona": 4, "persona_nombre": "Sofía Díaz Morales", "terreno": "Condominio Los Robles", "vivienda": null, "rol": "trabajador", "otorgada_por": "Carlos Muñoz Herrera", "uid_recibido": "04C1D2E3F4", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

**33. Trabajadora sin vivienda (Sofía) en Hall Torre A, por móvil → permitido** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/movil/` · `Authorization: Bearer «token de sofi»`

```json
{"acceso": 4}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 151, "acceso": 4, "acceso_nombre": "Hall Torre A", "fecha": "2026-12-13T00:36:00.300099-03:00", "resultado": "permitido", "motivo": "Autorización vigente: trabajador", "sentido": "entrada", "medio": "movil", "persona": 4, "persona_nombre": "Sofía Díaz Morales", "terreno": "Condominio Los Robles", "vivienda": null, "rol": "trabajador", "otorgada_por": "Carlos Muñoz Herrera", "uid_recibido": null, "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/151/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 151, "acceso": 4, "acceso_nombre": "Hall Torre A", "fecha": "2026-12-13T00:36:00.300099-03:00", "resultado": "permitido", "motivo": "Autorización vigente: trabajador", "sentido": "entrada", "medio": "movil", "persona": 4, "persona_nombre": "Sofía Díaz Morales", "terreno": "Condominio Los Robles", "vivienda": null, "rol": "trabajador", "otorgada_por": "Carlos Muñoz Herrera", "uid_recibido": null, "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```


### Invitaciones: duración, puerta distinta, revocación y vencimiento

**34. Detalle de la invitación usada: emisión + 30 min y estado utilizada** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/invitaciones/4/` · `Authorization: Bearer «token de ana»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 4, "nombre_invitado": "Camila Soto", "acceso": 1, "acceso_nombre": "Peatonal Norte", "solicitante": 2, "solicitante_nombre": "Ana Rojas Pinto", "emitida_en": "2026-12-13T00:35:52.930124-03:00", "duracion_minutos": 30, "vence_en": "2026-12-13T01:05:52.930124-03:00", "estado": "utilizada", "usada_en": "2026-12-13T00:35:54.772664-03:00", "revocada_en": null, "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/4/qr/", "codigo_qr": "«oculto»"}
```

**35. El cliente no puede imponer la duración → 400** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/invitaciones/` · `Authorization: Bearer «token de ana»`

```json
{"nombre_invitado": "Camila Soto", "acceso": 1, "duracion_minutos": 600}
```

Respuesta: **HTTP 400** (esperado 400)

```json
{"duracion_minutos": "Lo decide el servidor: no se envía."}
```

**36. Invitar por un acceso que Ana no administra (Hall Torre B) → 403** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/invitaciones/` · `Authorization: Bearer «token de ana»`

```json
{"nombre_invitado": "Camila Soto", "acceso": 5}
```

Respuesta: **HTTP 403** (esperado 403)

```json
{"detail": "Solo el administrador del terreno o un propietario administrador que tenga ese acceso puede invitar por él."}
```

**37. Segunda invitación (Pablo)** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/invitaciones/` · `Authorization: Bearer «token de ana»`

```json
{"nombre_invitado": "Pablo Díaz", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 5, "nombre_invitado": "Pablo Díaz", "acceso": 1, "duracion_minutos": 30, "vence_en": "2026-12-13T01:06:05.220159-03:00", "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/5/qr/", "codigo_qr": "«oculto»"}
```

**38. Puerta distinta (Reja Vehicular) → denegado, no consume** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/invitacion/` · sin autenticación

```json
{"codigo_qr": "«oculto»", "acceso": 2}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"intento_id": 152, "resultado": "denegado", "motivo": "La invitación no es para este acceso", "acceso": {"id": 2, "nombre": "Reja Vehicular"}}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/152/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 152, "acceso": 2, "acceso_nombre": "Reja Vehicular", "fecha": "2026-12-13T00:36:06.140671-03:00", "resultado": "denegado", "motivo": "La invitación no es para este acceso", "sentido": "entrada", "medio": "qr", "persona": null, "persona_nombre": null, "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": 5, "invitado": "Pablo Díaz", "solicitante": "Ana Rojas Pinto"}
```

**39. La misma invitación en la puerta correcta → permitido** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/invitacion/` · sin autenticación

```json
{"codigo_qr": "«oculto»", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"intento_id": 153, "resultado": "permitido", "motivo": "Invitación vigente", "acceso": {"id": 1, "nombre": "Peatonal Norte"}, "persona": {"nombre": "Pablo Díaz", "tipo": "invitado"}, "invitado_por": {"nombre": "Ana Rojas Pinto", "como": "propietario administrador de LR-A-101"}, "invitacion": {"id": 5, "emitida_en": "2026-12-13T00:36:05.220159-03:00", "vence_en": "2026-12-13T01:06:05.220159-03:00", "usada_en": "2026-12-13T00:36:07.971149-03:00", "duracion_minutos": 30, "ultimo_ajuste": null}, "invitacion_estado": "utilizada"}
```

**40. Código desconocido → denegado sin persona** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/invitacion/` · sin autenticación

```json
{"codigo_qr": "«oculto»", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"intento_id": 154, "resultado": "denegado", "motivo": "Código desconocido", "acceso": {"id": 1, "nombre": "Peatonal Norte"}}
```

Registro persistido: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/154/` (como carlos, administrador de los terrenos) → **HTTP 200**

```json
{"id": 154, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:36:08.920974-03:00", "resultado": "denegado", "motivo": "Código desconocido", "sentido": "entrada", "medio": "qr", "persona": null, "persona_nombre": null, "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}
```

**41. Tercera invitación (Rocío) para revocar** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/invitaciones/` · `Authorization: Bearer «token de ana»`

```json
{"nombre_invitado": "Rocío Pérez", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 6, "nombre_invitado": "Rocío Pérez", "acceso": 1, "duracion_minutos": 30, "vence_en": "2026-12-13T01:06:10.714217-03:00", "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/6/qr/", "codigo_qr": "«oculto»"}
```

**42. Ana revoca su invitación** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/invitaciones/6/revocar/` · `Authorization: Bearer «token de ana»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 6, "nombre_invitado": "Rocío Pérez", "acceso": 1, "acceso_nombre": "Peatonal Norte", "solicitante": 2, "solicitante_nombre": "Ana Rojas Pinto", "emitida_en": "2026-12-13T00:36:10.714217-03:00", "duracion_minutos": 30, "vence_en": "2026-12-13T01:06:10.714217-03:00", "estado": "revocada", "usada_en": null, "revocada_en": "2026-12-13T00:36:11.496414-03:00", "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/6/qr/", "codigo_qr": "«oculto»"}
```

**43. Canje de la invitación revocada → denegado** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/invitacion/` · sin autenticación

```json
{"codigo_qr": "«oculto»", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"intento_id": 155, "resultado": "denegado", "motivo": "Invitación revocada", "acceso": {"id": 1, "nombre": "Peatonal Norte"}}
```

**44. Canje de una invitación vencida (semillas, TR-D001) → denegado** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/invitacion/` · sin autenticación

Invitación de ejemplo creada por `semillas` ya vencida (ningún código de semillas queda vigente).

```json
{"codigo_qr": "«oculto»", "acceso": 1001}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"intento_id": 156, "resultado": "denegado", "motivo": "Invitación vencida", "acceso": {"id": 1001, "nombre": "Acceso Principal D001"}}
```

**45. Cuarta invitación (Tomás) para ajustar** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/invitaciones/` · `Authorization: Bearer «token de ana»`

```json
{"nombre_invitado": "Tomás Ruiz", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 7, "nombre_invitado": "Tomás Ruiz", "acceso": 1, "duracion_minutos": 30, "vence_en": "2026-12-13T01:06:14.433473-03:00", "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/7/qr/", "codigo_qr": "«oculto»"}
```

**46. La solicitante no ajusta la duración → 403** ✔

Solicitud: `PATCH https://52-73-23-163.sslip.io/api/invitaciones/7/duracion/` · `Authorization: Bearer «token de ana»`

```json
{"duracion_minutos": 60}
```

Respuesta: **HTTP 403** (esperado 403)

```json
{"detail": "Solo el administrador del terreno ajusta la duración de una invitación."}
```

**47. El administrador ajusta a 60 min: misma emisión, nuevo vencimiento** ✔

Solicitud: `PATCH https://52-73-23-163.sslip.io/api/invitaciones/7/duracion/` · `Authorization: Bearer «token de carlos»`

```json
{"duracion_minutos": 60}
```

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 7, "nombre_invitado": "Tomás Ruiz", "acceso": 1, "acceso_nombre": "Peatonal Norte", "solicitante": 2, "solicitante_nombre": "Ana Rojas Pinto", "emitida_en": "2026-12-13T00:36:14.433473-03:00", "duracion_minutos": 60, "vence_en": "2026-12-13T01:36:14.433473-03:00", "estado": "vigente", "usada_en": null, "revocada_en": null, "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/7/qr/", "codigo_qr": "«oculto»"}
```

**48. Duración inválida (0) → 400** ✔

Solicitud: `PATCH https://52-73-23-163.sslip.io/api/invitaciones/7/duracion/` · `Authorization: Bearer «token de carlos»`

```json
{"duracion_minutos": 0}
```

Respuesta: **HTTP 400** (esperado 400)

```json
{"duracion_minutos": ["Asegúrese de que este valor es mayor o igual a 1."]}
```

**49. Ajustar una invitación ya utilizada → 400** ✔

Solicitud: `PATCH https://52-73-23-163.sslip.io/api/invitaciones/4/duracion/` · `Authorization: Bearer «token de carlos»`

```json
{"duracion_minutos": 60}
```

Respuesta: **HTTP 400** (esperado 400)

```json
{"estado": "Solo se ajusta una invitación vigente: está utilizada."}
```

**50. El administrador cambia la duración predeterminada de Los Robles a 45** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/terrenos/1/duracion-invitaciones/` · `Authorization: Bearer «token de carlos»`

```json
{"duracion_minutos": 45}
```

Respuesta: **HTTP 200** (esperado 200)

```json
{"id": 1, "codigo": "TR-ROBLES", "nombre": "Condominio Los Robles", "direccion": "Av. Los Robles 1500, Ñuñoa", "administrador": 1, "administrador_nombre": "Carlos Muñoz Herrera", "latitud": "-33.456900", "longitud": "-70.597800", "activo": true, "creado_en": "2026-12-13T00:35:06.130031-03:00", "edificios": ["Torre A", "Torre B"], "total_viviendas": 3, "total_puntos_acceso": 7, "duracion_invitacion_minutos": 45}
```

**51. Nueva invitación: sale con 45 minutos** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/invitaciones/` · `Authorization: Bearer «token de ana»`

```json
{"nombre_invitado": "Javiera Leiva", "acceso": 1}
```

Respuesta: **HTTP 201** (esperado 201)

```json
{"id": 8, "nombre_invitado": "Javiera Leiva", "acceso": 1, "duracion_minutos": 45, "vence_en": "2026-12-13T01:21:19.651033-03:00", "link_qr": "https://52-73-23-163.sslip.io/api/invitaciones/8/qr/", "codigo_qr": "«oculto»"}
```

**52. Auditoría de la duración: quién, cuándo, anterior y nuevo** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/ajustes-duracion/?terreno=1&ordering=-fecha_hora` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 2, "next": null, "previous": null, "results": [{"id": 3, "fecha_hora": "2026-12-13T00:36:19.038779-03:00", "cambiado_por": "carlos", "tipo": "predeterminada del terreno", "terreno": 1, "invitacion": null, "anterior_minutos": 30, "nuevo_minutos": 45}, {"id": 2, "fecha_hora": "2026-12-13T00:36:16.280086-03:00", "cambiado_por": "carlos", "tipo": "invitacion", "terreno": 1, "invitacion": 7, "anterior_minutos": 30, "nuevo_minutos": 60}]}
```


### Historial, paginación y ordenamiento

**53. Historial del administrador: página 1** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 26, "next": "https://52-73-23-163.sslip.io/api/intentos-acceso/?page=2", "previous": null, "results": [{"id": 155, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:36:12.580775-03:00", "resultado": "denegado", "motivo": "Invitación revocada", "sentido": "entrada", "medio": "qr", "persona": null, "persona_nombre": null, "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": 6, "invitado": "Rocío Pérez", "solicitante": "Ana Rojas Pinto"}, {"id": 154, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:36:08.920974-03:00", "resultado": "denegado", "motivo": "Código desconocido", "sentido": "entrada", "medio": "qr", "persona": null, "persona_nombre": null, "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}, {"id": 153, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:36:07.971149-03:00", "resultado": "permitido", "motivo": "Invitación vigente", "sentido": "entrada", "medio": "qr", "persona": null, "persona_nombre": null, "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": null, "distancia_m": null, "invitacion": 5, "invitado": "Pablo Díaz", "solicitante": "Ana Rojas Pinto"}, "… 7 más en esta página"]}
```

**54. Historial: página 2** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/?page=2` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 26, "next": "https://52-73-23-163.sslip.io/api/intentos-acceso/?page=3", "previous": "https://52-73-23-163.sslip.io/api/intentos-acceso/", "results": [{"id": 145, "acceso": 10, "acceso_nombre": "Puerta Casa 7", "fecha": "2026-12-13T00:35:47.708154-03:00", "resultado": "denegado", "motivo": "Sin autorización en este terreno", "sentido": "entrada", "medio": "uid", "persona": 4, "persona_nombre": "Sofía Díaz Morales", "terreno": "Condominio El Bosque", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": "04C1D2E3F4", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}, {"id": 144, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:35:45.665728-03:00", "resultado": "denegado", "motivo": "Credencial bloqueada", "sentido": "entrada", "medio": "uid", "persona": 8, "persona_nombre": "Lucas Vera Ortiz", "terreno": "Condominio Los Robles", "vivienda": null, "rol": null, "otorgada_por": null, "uid_recibido": "04A7B8C9D0", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}, {"id": 143, "acceso": 1, "acceso_nombre": "Peatonal Norte", "fecha": "2026-12-13T00:35:43.925599-03:00", "resultado": "permitido", "motivo": "Autorización vigente: propietario_admin", "sentido": "entrada", "medio": "uid", "persona": 2, "persona_nombre": "Ana Rojas Pinto", "terreno": "Condominio Los Robles", "vivienda": "LR-A-101", "rol": "propietario_admin", "otorgada_por": null, "uid_recibido": "04A1B2C3D4", "distancia_m": null, "invitacion": null, "invitado": null, "solicitante": null}, "… 7 más en esta página"]}
```

**55. Terrenos por nombre ascendente** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/terrenos/?ordering=nombre` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 2, "next": null, "previous": null, "results": [{"id": 2, "codigo": "TR-BOSQUE", "nombre": "Condominio El Bosque", "direccion": "Camino El Bosque 320, Peñalolén", "administrador": 1, "administrador_nombre": "Carlos Muñoz Herrera", "latitud": "-33.489100", "longitud": "-70.548300", "activo": true, "creado_en": "2026-12-13T00:35:06.131787-03:00", "edificios": [], "total_viviendas": 2, "total_puntos_acceso": 3, "duracion_invitacion_minutos": 30}, {"id": 1, "codigo": "TR-ROBLES", "nombre": "Condominio Los Robles", "direccion": "Av. Los Robles 1500, Ñuñoa", "administrador": 1, "administrador_nombre": "Carlos Muñoz Herrera", "latitud": "-33.456900", "longitud": "-70.597800", "activo": true, "creado_en": "2026-12-13T00:35:06.130031-03:00", "edificios": ["Torre A", "Torre B"], "total_viviendas": 3, "total_puntos_acceso": 7, "duracion_invitacion_minutos": 45}]}
```

**56. Terrenos por nombre descendente** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/terrenos/?ordering=-nombre` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 2, "next": null, "previous": null, "results": [{"id": 1, "codigo": "TR-ROBLES", "nombre": "Condominio Los Robles", "direccion": "Av. Los Robles 1500, Ñuñoa", "administrador": 1, "administrador_nombre": "Carlos Muñoz Herrera", "latitud": "-33.456900", "longitud": "-70.597800", "activo": true, "creado_en": "2026-12-13T00:35:06.130031-03:00", "edificios": ["Torre A", "Torre B"], "total_viviendas": 3, "total_puntos_acceso": 7, "duracion_invitacion_minutos": 45}, {"id": 2, "codigo": "TR-BOSQUE", "nombre": "Condominio El Bosque", "direccion": "Camino El Bosque 320, Peñalolén", "administrador": 1, "administrador_nombre": "Carlos Muñoz Herrera", "latitud": "-33.489100", "longitud": "-70.548300", "activo": true, "creado_en": "2026-12-13T00:35:06.131787-03:00", "edificios": [], "total_viviendas": 2, "total_puntos_acceso": 3, "duracion_invitacion_minutos": 30}]}
```

**57. Ema solo ve sus propios intentos (aunque filtre por otra persona)** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/intentos-acceso/?persona=4` · `Authorization: Bearer «token de ema»`

Respuesta: **HTTP 200** (esperado 200)

```json
{"count": 0, "next": null, "previous": null, "results": []}
```


### Validaciones y errores

**58. Móvil sin token → 401** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/movil/` · sin autenticación

```json
{"acceso": 10}
```

Respuesta: **HTTP 401** (esperado 401)

```json
{"detail": "Las credenciales de autenticación no se proveyeron."}
```

**59. Lector con clave incorrecta → 401** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/uid/` · `Authorization: Lector clave-inventada` (valor inventado)

```json
{"uid": "04A1B2C3D4"}
```

Respuesta: **HTTP 401** (esperado 401)

```json
{"detail": "Clave de lector inválida o lector desactivado."}
```

**60. JWT de un residente en el endpoint UID → 401 (no suplanta titulares)** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/uid/` · `Authorization: Bearer «token de ema»`

```json
{"uid": "04A1B2C3D4"}
```

Respuesta: **HTTP 401** (esperado 401)

```json
{"detail": "Las credenciales de autenticación no se proveyeron."}
```

**61. UID con formato inválido → 400** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/uid/` · `Authorization: Lector «clave del lector Peatonal Norte»`

```json
{"uid": "no-es-hex"}
```

Respuesta: **HTTP 400** (esperado 400)

```json
{"uid": ["El UID debe ser hexadecimal (4 a 32 caracteres)."]}
```

**62. El cliente intenta elegir el medio → 400** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/movil/` · `Authorization: Bearer «token de ema»`

```json
{"acceso": 10, "medio": "uid"}
```

Respuesta: **HTTP 400** (esperado 400)

```json
{"medio": "Lo decide el servidor: no se envía."}
```

**63. Credencial con UID repetido → 400** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/credenciales/` · `Authorization: Bearer «token de carlos»`

```json
{"uid": "04a1b2c3d4", "persona": 3}
```

Respuesta: **HTTP 400** (esperado 400)

```json
{"uid": ["Ya existe una credencial con este UID."]}
```

**64. Nombre de menos de 3 caracteres → 400** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/terrenos/` · `Authorization: Bearer «token de admin (personal de SmartConnect)»`

```json
{"codigo": "TR-AB", "nombre": "AB", "direccion": "Calle 1", "administrador": 1}
```

Respuesta: **HTTP 400** (esperado 400)

```json
{"nombre": ["Asegúrese de que este campo tenga al menos 3 caracteres."]}
```

**65. Residente modifica un terreno → 403** ✔

Solicitud: `PATCH https://52-73-23-163.sslip.io/api/terrenos/1/` · `Authorization: Bearer «token de ema»`

```json
{"nombre": "Otro"}
```

Respuesta: **HTTP 403** (esperado 403)

```json
{"detail": "No tienes permiso para realizar esta acción sobre este recurso."}
```

**66. Objeto inexistente → 404** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/terrenos/99999/` · `Authorization: Bearer «token de carlos»`

Respuesta: **HTTP 404** (esperado 404)

```json
{"detail": "No Terreno matches the given query."}
```

**67. Ruta inexistente → 404 (handler404 con DEBUG=False)** ✔

Solicitud: `GET https://52-73-23-163.sslip.io/api/no-existe/` · sin autenticación

Respuesta: **HTTP 404** (esperado 404)

```json
{"detail": "La ruta /api/no-existe/ no existe."}
```

**68. Acceso inexistente en un intento → 404** ✔

Solicitud: `POST https://52-73-23-163.sslip.io/api/accesos/movil/` · `Authorization: Bearer «token de ema»`

```json
{"acceso": 99999}
```

Respuesta: **HTTP 404** (esperado 404)

```json
{"detail": "No PuntoAcceso matches the given query."}
```

