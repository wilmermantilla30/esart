# Contrato de la API de integración ESART ↔ Vulcano

**Versión:** 0.1 (borrador para acordar entre ESART y Vulcano)
**Fecha:** 2026-12-11
**Responde a:** `requerimiento_integracion_esart.md` de Vulcano, versión 0.3 (CU-01 a CU-08 y su §10).
**Base:** contrato de la API de ESART v0.26 (`docs/contrato_api.md`): formato de error (§1.2), cédula y regla de
habilitación (§3).

> **Qué es este documento.** Define cómo un sistema externo (hoy, solo Vulcano) consulta a ESART y le entrega
> disparos. Es una API **aparte** de la del front de ESART: otra autenticación, otras rutas y otros permisos.
> Vulcano programa contra este contrato y ESART se compromete a responder con esta forma. Cualquier cambio se
> acuerda entre los dos proyectos, sube la versión y se anota en §11.

---

## 1. Principios

1. **ESART es la fuente de verdad** del padrón artillero y de la habilitación APTO / NO APTO. La API entrega el
   resultado **del momento**: ESART no guarda respuestas para Vulcano ni le devuelve datos viejos.
2. **Datos mínimos.** Cada ruta devuelve solo los campos del caso de uso que la usa (§4 a §7). Nunca salen
   cursos, notas, historial académico, documentos, categoría, género, especialidad ni datos de contacto.
3. **Sin listar el padrón.** Ninguna ruta pagina ni devuelve el padrón completo. Solo hay consulta por cédula
   exacta (individual o por lote) y una búsqueda limitada a 10 resultados (§5).
4. **Solo lectura, con una excepción:** la entrega de disparos (CU-06, §7), que solo crea, corrige o anula los
   registros enviados por el mismo sistema.
5. **Todo queda auditado** en ESART con el usuario de Vulcano que originó la petición (§9).
6. **Intranet.** La integración no depende de internet ni de servicios externos (Cloudflare incluido) (§2.1).

---

## 2. Conexión y autenticación de sistema a sistema

### 2.1 Red y transporte — ✅ decidido (2026-12-11)

- Vulcano llama a ESART **por la intranet, con HTTPS**. El servidor de ESART publica la API de integración con un
  **certificado TLS interno** (emitido por la autoridad interna o autofirmado). Vulcano confía en ese certificado de
  forma explícita: su ruta va en el `.env` de Vulcano. **Nunca** se desactiva la validación del certificado.
- **No** se usa el dominio público ni el túnel de Cloudflare: si internet cae, la integración sigue funcionando.
- Dirección base (la confirma la administración del servidor al desplegar):
  `https://<servidor-esart-intranet>:<puerto>/api/integracion/v1`
- **HTTP plano se rechaza:** la llave nunca viaja sin cifrar.
- **Lista de IP permitidas:** cada credencial solo se acepta desde las IP del servidor de Vulcano registradas en
  ESART. Una petición con llave válida desde otra IP se responde **403** `SIN_PERMISO` y se audita.

### 2.2 Credencial

- **Una llave por sistema** (hoy, `VULCANO`). Formato: `esart_int_` seguido de 43 caracteres aleatorios
  (256 bits, base64url).
- Viaja en la cabecera `Authorization: Bearer <llave>`. Para el front de ESART se descartó Bearer por el riesgo de
  XSS (contrato v0.2); aquí no hay navegador: la llave vive solo en el backend de Vulcano.
- **ESART no guarda la llave**, solo su huella SHA-256, y la compara en tiempo constante. La llave se muestra **una
  sola vez**, al crearla.
- **Vulcano la guarda en su `.env`**, nunca en el código, en el repositorio ni en los registros.
- Rotación: puede haber **dos llaves activas** del mismo sistema mientras se cambia una por otra. La vieja se revoca
  cuando Vulcano confirma que usa la nueva.
- Revocación inmediata desde ESART. Una llave revocada, vencida o desconocida recibe la misma respuesta **401**
  `NO_AUTENTICADO`, sin detalle.
- Sin cookies, sin CSRF y sin TOTP: no hay un humano en la petición. La identidad humana la aporta
  `X-Usuario-Origen` (§2.4).

### 2.3 Permisos de la credencial (alcances)

La credencial de Vulcano tiene **solo** estos cuatro alcances. Cualquier otra ruta de ESART (incluida toda la API
del front, `/api/...` fuera de `/api/integracion`) responde **401** a una llave de integración.

| Alcance | Rutas | Casos de uso |
|---|---|---|
| `HABILITACION_CONSULTAR` | §4.1 y §4.2 | CU-01, CU-02, CU-03, CU-04, CU-05 |
| `PADRON_BUSCAR` | §5 | CU-07 |
| `PADRON_REVISAR` | §6 | CU-08 |
| `DISPAROS_ENTREGAR` | §7 | CU-06 |

Una ruta sin el alcance correspondiente responde **403** `SIN_PERMISO`.

### 2.4 Cabeceras de cada petición

| Cabecera | Obligatoria | Contenido |
|---|---|---|
| `Authorization` | Sí | `Bearer esart_int_...` |
| `X-Usuario-Origen` | Sí | Usuario de Vulcano que origina la petición: 1 a 60 caracteres `A-Z a-z 0-9 . _ @ : -`. Para tareas automáticas (CU-04, CU-08 periódico, reenvío de disparos) se usa `SISTEMA:<tarea>`, por ejemplo `SISTEMA:alertas` |
| `X-Id-Peticion` | No (recomendada) | UUID que genera Vulcano. ESART lo guarda en la auditoría y lo devuelve en la respuesta, para cruzar los registros de los dos sistemas |
| `Content-Type` | En `POST` y `PUT` | `application/json` |

`X-Usuario-Origen` ausente o mal formado → **422** `DATOS_INVALIDOS`.

**Responsabilidad de Vulcano:** ESART no puede comprobar los permisos internos de Vulcano. Vulcano solo llama a la
búsqueda del padrón (§5) desde la pantalla de administración de usuarios y solo con usuarios que tengan ese permiso.
Lo mismo aplica al resto de rutas: el usuario de origen que se declara es el que queda en la auditoría de ESART.

### 2.5 Cabeceras de cada respuesta

- `X-Contrato-Version: 0.1`
- `X-Id-Peticion`: el que envió Vulcano o, si no envió, uno generado por ESART.
- `Cache-Control: no-store`: son datos personales y nadie en el camino debe guardarlos.

---

## 3. Convenciones

| Tema | Convención |
|---|---|
| Rutas | Prefijo `/api/integracion/v1`. Una versión mayor nueva (`/v2`) solo con un cambio incompatible acordado |
| Formato | JSON UTF-8, campos en español y `snake_case` |
| Fechas | `"AAAA-MM-DD"` (fechas de negocio); `"AAAA-MM-DDTHH:MM:SSZ"` (instantes, en UTC) |
| Cédula | Solo dígitos, de 5 a 15. ESART quita puntos, espacios y guiones antes de validar. En esta API la cédula **nunca** se enmascara |
| Cédulas en la URL | **Nunca.** Toda consulta con cédulas va en el cuerpo de un `POST`, para que no queden en registros de acceso ni de proxies |
| Valores de lista | En MAYÚSCULAS, tal como en la API de ESART (`APTO`, `NO_APTO`, `VIGENTE`...) |
| Errores | Formato único de ESART (contrato v0.26 §1.2), códigos en §8 |
| Campos desconocidos | ESART rechaza en el cuerpo los campos que no estén en el contrato (**422**). Vulcano debe ignorar campos nuevos en las respuestas: agregar un campo a una respuesta no es un cambio incompatible |

---

## 4. Habilitación

La regla es la misma de la pantalla de ESART (contrato v0.26 §3), con los parámetros vigentes en el panel de
Parámetros de ESART: `APTO` = militar **activo** y (**curso habilitante aprobado** o **reentrenamiento vigente**).

Campos comunes de un resultado de habilitación:

| Campo | Tipo | Contenido |
|---|---|---|
| `resultado` | `APTO` \| `NO_APTO` | |
| `motivos` | lista de texto | Por qué es `NO_APTO`; vacía si es `APTO` |
| `reentrenamiento` | objeto o `null` | El reentrenamiento más reciente no anulado: `{ "vence": "AAAA-MM-DD", "estado": "VIGENTE" \| "POR_VENCER" \| "VENCIDO" }`. `null` si no tiene ninguno |
| `habilitacion_vence` | fecha o `null` | Último día en que el `APTO` se sostiene por fecha. Si el `APTO` depende solo del reentrenamiento, es su vencimiento. `null` si es `APTO` por curso habilitante (no vence por fecha) o si es `NO_APTO`. Vulcano lo usa para no usar su caché más allá de esa fecha (regla 4 de su §7) |

`POR_VENCER` = vence dentro de los días de alerta del panel de Parámetros de ESART (hoy 60).

### 4.1 `POST /api/integracion/v1/habilitacion/verificar` — individual con identidad (CU-01, CU-02)

Para asignar un comandante o un operador. Es la **única** consulta de habilitación que devuelve nombre y grado.

**Petición:**
```json
{ "cedula": "100000001" }
```

**200:**
```json
{
  "nombre_completo": "Pedro Pablo Pérez Gómez",
  "grado": "CP",
  "resultado": "NO_APTO",
  "motivos": ["No tiene curso SACLI o SACME aprobado.", "Reentrenamiento vencido el 17-sep-2026."],
  "reentrenamiento": { "vence": "2026-09-17", "estado": "VENCIDO" },
  "habilitacion_vence": null,
  "evaluado_en": "2026-12-11T15:04:22Z"
}
```

- `evaluado_en`: instante en que ESART evaluó la regla. Vulcano lo muestra ("verificado a las HH:MM") y lo
  registra con la asignación.
- **404** `ARTILLERO_NO_ENCONTRADO`: la cédula no está en el padrón. Vulcano no asigna (su decisión 1).
- Militar **inactivo**: responde **200** con `NO_APTO` y el motivo "El militar figura como inactivo." (la identidad
  existe; Vulcano decide con su regla de advertencia).

### 4.2 `POST /api/integracion/v1/habilitacion/lote` — por lote, sin identidad (CU-03, CU-04, CU-05)

**Petición:**
```json
{ "cedulas": ["100000001", "100000002", "100000003"] }
```

- De **1 a 500** cédulas por petición. Para unas 4.000 (CU-04), Vulcano envía 8 peticiones seguidas, una tras otra
  (no en paralelo).
- Las cédulas repetidas se cuentan una sola vez.
- Una cédula mal formada invalida la petición completa: **422** `DATOS_INVALIDOS` con cada posición inválida en
  `detalle.campos` (por ejemplo `"cedulas.7"`).

**200:**
```json
{
  "evaluado_en": "2026-12-11T15:04:22Z",
  "resultados": [
    {
      "cedula": "100000001",
      "encontrado": true,
      "resultado": "APTO",
      "motivos": [],
      "reentrenamiento": { "vence": "2027-01-20", "estado": "POR_VENCER" },
      "habilitacion_vence": "2027-01-20"
    },
    {
      "cedula": "100000002",
      "encontrado": true,
      "resultado": "APTO",
      "motivos": [],
      "reentrenamiento": null,
      "habilitacion_vence": null
    },
    { "cedula": "100000003", "encontrado": false }
  ]
}
```

- `resultados` va **en el mismo orden** en que llegaron las cédulas (sin repetidas). `cedula` es la misma que envió
  Vulcano (normalizada), para que pueda emparejar cada respuesta; no es un dato nuevo.
- Sin nombres ni grados: Vulcano ya los tiene de la asignación.
- `encontrado: false` = no está en el padrón. Vulcano muestra "No registrado en ESART". No es un error de la petición.
- Todo el lote se evalúa en el mismo instante, `evaluado_en`.

### 4.3 Verificación por sistema de armas (contemplada, no activa)

Cuando ESART active la verificación por sistema (contrato v0.26 §3, hoy **409**), §4.1 y §4.2 aceptarán un campo
opcional:

```json
{ "cedula": "100000001", "sistema": { "tipo": "OBUS", "calibre": "105MM" } }
```

- **Mientras no esté activa**, una petición con `sistema` responde **409** `VERIFICACION_POR_SISTEMA_NO_HABILITADA`.
  Vulcano no debe enviarlo; si lo hace, vuelve a consultar sin `sistema` (habilitación general, su decisión 2).
- Los valores de `tipo` y `calibre` y su equivalencia con el catálogo de ESART se acuerdan en la versión del
  contrato que la active.

---

## 5. `POST /api/integracion/v1/padron/buscar` — búsqueda en el padrón (CU-07)

Única búsqueda por nombre. Solo para crear usuarios de Vulcano.

**Petición:**
```json
{ "texto": "pérez gómez" }
```

Reglas de coincidencia:
- Si `texto` (sin puntos, espacios ni guiones) tiene **solo dígitos**, es **cédula exacta** (5 a 15 dígitos). No hay
  búsqueda parcial por cédula.
- Si no, es búsqueda por **nombre o apellido**: de **3 a 60 caracteres**, sin distinguir mayúsculas ni tildes. Cada
  palabra (mínimo 3 letras) debe aparecer al comienzo de alguna palabra de los nombres o apellidos. Ejemplo: `"per gom"`
  encuentra a "Pedro Pablo Pérez Gómez"; `"ez"` no se acepta (**422**).
- Resultados ordenados por apellidos y nombres. **Máximo 10**. Sin paginación: si hay más, `truncado: true` y el
  administrador debe afinar la búsqueda.
- Límite propio: **20 búsquedas por minuto** por credencial (§8.2).

**200:**
```json
{
  "resultados": [
    {
      "cedula": "100000001",
      "nombre_completo": "Pedro Pablo Pérez Gómez",
      "grado": "CP",
      "unidad": { "sigla": "BAACA1", "nombre": "Batallón de Artillería de Campaña N°1" },
      "activo": true
    }
  ],
  "truncado": false
}
```

- `unidad` es `null` si el militar no tiene unidad registrada.
- Sin resultados: **200** con `resultados: []` (no es 404).
- Se devuelven también los inactivos, con `activo: false`, para que el administrador entienda por qué no puede
  crearlos. Vulcano no crea cuentas de inactivos.

---

## 6. `POST /api/integracion/v1/padron/revisar` — revisión de usuarios activos (CU-08)

**Petición:**
```json
{ "cedulas": ["100000001", "100000004"] }
```

- De **1 a 500** cédulas por petición, con las mismas reglas de §4.2 (repetidas una vez, mal formada invalida todo,
  mismo orden en la respuesta).
- Para la consulta al iniciar sesión, Vulcano envía una sola cédula.

**200:**
```json
{
  "revisado_en": "2026-12-11T15:04:22Z",
  "resultados": [
    {
      "cedula": "100000001",
      "encontrado": true,
      "activo": true,
      "grado": "SS",
      "unidad": { "sigla": "BAACA1", "nombre": "Batallón de Artillería de Campaña N°1" }
    },
    { "cedula": "100000004", "encontrado": false }
  ]
}
```

- Sin nombre: no cambia con un ascenso. Si Vulcano lo necesita, lo toma al crear la cuenta (§5).
- `encontrado: false` o `activo: false` → Vulcano desactiva la cuenta y cierra sus sesiones (su §4, CU-08).

---

## 7. Disparos atribuidos (CU-06, Vulcano → ESART)

ESART guarda cada registro en una tabla propia de la integración (`esart.disparos_atribuidos`, ver §10). Queda ligado
al militar por su cédula y conserva el sistema y la unidad **tal como los envía Vulcano**: los catálogos de los dos
sistemas son distintos. ESART intenta conciliar la unidad con su catálogo por sigla y, si no coincide, por nombre.
Si no lo logra, guarda el texto igual. Mostrar los disparos en la hoja de vida de ESART es una historia aparte.

### 7.1 `PUT /api/integracion/v1/disparos/{id_registro}` — entregar o corregir

`id_registro` es el **identificador único del registro en Vulcano**: de 1 a 64 caracteres `A-Z a-z 0-9 _ -`
(se recomienda un UUID). Es la clave para no duplicar: el mismo `id_registro` es siempre el mismo registro.

**Petición:**
```json
{
  "version": 1,
  "cedula_comandante": "100000001",
  "sistema": { "tipo": "OBUS", "modelo": "LG1 MK III", "calibre": "105MM", "numero_serie": "639" },
  "fecha": "2026-12-10",
  "cantidad": 12,
  "naturaleza": "ENTRENAMIENTO",
  "unidad": { "sigla": "BAACA1", "nombre": "Batallón de Artillería de Campaña N°1" }
}
```

| Campo | Regla |
|---|---|
| `version` | Entero ≥ 1. Vulcano lo sube en 1 con cada corrección del mismo registro |
| `cedula_comandante` | Cédula (§3). Debe estar en el padrón; puede estar inactivo (los disparos son históricos) |
| `sistema.tipo` | Obligatorio, hasta 60 caracteres |
| `sistema.modelo` | Opcional, hasta 100 caracteres |
| `sistema.calibre` | Obligatorio, hasta 30 caracteres |
| `sistema.numero_serie` | Obligatorio, hasta 60 caracteres |
| `fecha` | No futura; no anterior al 2000-01-01 |
| `cantidad` | Entero de 1 a 100.000 |
| `naturaleza` | `ENTRENAMIENTO` u `OPERACION` |
| `unidad.sigla`, `unidad.nombre` | Obligatorios, hasta 30 y 200 caracteres |

No se aceptan coordenadas, blancos, nombre de la operación, ejercicio de tiro ni ningún otro dato operacional: un
campo de más responde **422**.

Respuestas:

| Caso | HTTP | Cuerpo |
|---|---|---|
| `id_registro` nuevo | **201** | Registro guardado (abajo) |
| Misma `version` y mismos datos (reenvío por reintento) | **200** | El registro, sin cambios y sin contarse dos veces |
| `version` mayor que la guardada (corrección) | **200** | El registro corregido; el antes y el después quedan en la auditoría |
| `version` menor que la guardada | **409** | `VERSION_DESACTUALIZADA`, `detalle.version_actual` |
| Misma `version` con datos distintos | **409** | `CONFLICTO_DE_VERSION`, `detalle.version_actual` |
| Registro anulado | **409** | `REGISTRO_ANULADO` (una anulación no se revierte; Vulcano envía un registro nuevo) |
| Cédula fuera del padrón | **404** | `ARTILLERO_NO_ENCONTRADO`: Vulcano lo deja pendiente para revisión |

**201 / 200:**
```json
{
  "id_registro": "6f1c2d9e-5b7a-4c8e-9d3f-2a1b0c9d8e7f",
  "version": 1,
  "estado": "VIGENTE",
  "unidad_conciliada": true,
  "recibido_en": "2026-12-11T15:04:22Z",
  "actualizado_en": "2026-12-11T15:04:22Z"
}
```

Una corrección puede cambiar cualquier campo, incluida `cedula_comandante` (si se atribuyó a quien no era).

### 7.2 `POST /api/integracion/v1/disparos/{id_registro}/anular`

**Petición:**
```json
{ "version": 2, "motivo": "Registro duplicado en Vulcano." }
```

- `version` mayor que la guardada (normalmente la guardada + 1). `motivo`: de 5 a 300 caracteres.
- **200** con el registro en estado `ANULADO`. El registro no se borra: deja de contar y queda en la auditoría.
- Repetir la misma anulación (misma `version`) → **200** sin cambios.
- **404** `RECURSO_NO_ENCONTRADO` si el `id_registro` no existe.

### 7.3 `GET /api/integracion/v1/disparos/{id_registro}`

Para conciliar después de un corte de red (por ejemplo, si Vulcano no supo si ESART recibió un envío). Devuelve el
mismo cuerpo de §7.1 más los datos guardados. **404** `RECURSO_NO_ENCONTRADO` si no existe. Solo ve los registros
de su propio sistema.

### 7.4 Reintentos (garantía de "nunca se pierde ni se duplica")

- Si la petición falla por red, tiempo de espera, **429** o **503**, Vulcano reenvía **el mismo cuerpo** con el
  mismo `id_registro` y la misma `version`. ESART responde 200 sin duplicar.
- Espera recomendada entre reintentos: exponencial desde 30 s hasta 30 min, respetando `Retry-After` cuando venga.
- **404**, **409** y **422** no se reintentan: requieren revisión en Vulcano.

---

## 8. Errores y límites

### 8.1 Códigos

Formato único de ESART:
```json
{ "error": { "codigo": "DATOS_INVALIDOS", "mensaje": "Hay cédulas con formato inválido.",
             "detalle": { "campos": [ { "campo": "cedulas.7", "motivo": "La cédula debe tener de 5 a 15 dígitos." } ] } } }
```

| HTTP | `codigo` | Cuándo | Qué hace Vulcano |
|---|---|---|---|
| 401 | `NO_AUTENTICADO` | Sin llave, llave desconocida, revocada o vencida | No reintentar. Alertar al administrador de Vulcano |
| 403 | `SIN_PERMISO` | La credencial no tiene el alcance o la IP no está permitida | No reintentar. Alertar al administrador |
| 404 | `ARTILLERO_NO_ENCONTRADO` | Cédula fuera del padrón (§4.1, §7.1) | Según su caso de uso |
| 404 | `RECURSO_NO_ENCONTRADO` | Ruta o `id_registro` inexistente | Error de programación, o registro nunca recibido |
| 405 | `METODO_NO_PERMITIDO` | Método equivocado | Error de programación |
| 409 | `VERIFICACION_POR_SISTEMA_NO_HABILITADA` | Se envió `sistema` (§4.3) | Consultar sin `sistema` |
| 409 | `VERSION_DESACTUALIZADA` / `CONFLICTO_DE_VERSION` / `REGISTRO_ANULADO` | §7 | Revisar en Vulcano |
| 413 | `LOTE_DEMASIADO_GRANDE` | Más de 500 cédulas, o `Content-Length` de más de 64 KB | Partir el lote |
| 422 | `DATOS_INVALIDOS` | Datos mal formados; `detalle.campos` dice cuáles | Error de programación o de datos |
| 429 | `DEMASIADAS_PETICIONES` | Se superó un límite de §8.2. Trae la cabecera `Retry-After` (segundos) | Esperar y reintentar |
| 500 | `ERROR_INTERNO` | Falla inesperada; nunca trae detalles técnicos | Tratar como ESART no disponible |
| 503 | `SERVICIO_NO_DISPONIBLE` | ESART está arriba, pero su base de datos no responde | Tratar como ESART no disponible |

**"ESART no disponible"** para Vulcano es: **503**, **500**, error de conexión o TLS, o tiempo de espera agotado.
En esos casos aplica su caché o su cola de pendientes (su §8). Un **4xx no** es "no disponible": la respuesta es
definitiva.

### 8.2 Límites

| Límite | Valor |
|---|---|
| Cédulas por lote (§4.2, §6) | 500 |
| Resultados de búsqueda (§5) | 10 |
| Tamaño del cuerpo | 64 KB |
| Peticiones por minuto, por credencial (todas las rutas) | 300 |
| Búsquedas en el padrón por minuto, por credencial | 20 |
| Peticiones simultáneas por credencial | 10 |

Los límites se cuentan por credencial, no por usuario de origen. Cambiarlos es un cambio de contrato (§11).

### 8.3 Tiempos de respuesta (objetivo, medidos en el servidor de ESART)

| Ruta | Objetivo (95 % de las peticiones) |
|---|---|
| §4.1 verificar | Menos de 1 s |
| §4.2 lote de 500 / §6 revisar 500 | Menos de 3 s |
| §5 buscar | Menos de 1 s |
| §7 disparos | Menos de 1 s |

Tiempos de espera recomendados en Vulcano: **5 s** para consultas individuales, búsqueda y disparos; **15 s** para
lotes. Agotado ese tiempo, Vulcano lo trata como "ESART no disponible".

### 8.4 Salud: `GET /api/integracion/v1/salud`

Con la llave y cualquier alcance, sin `X-Usuario-Origen`. No se audita. Sirve para que Vulcano distinga "ESART
no responde" de "la llave está mal".

- **200** `{ "estado": "ok", "version_contrato": "0.1" }`
- **503** `SERVICIO_NO_DISPONIBLE` si la base de datos no responde.

---

## 9. Auditoría en ESART — ✅ decidido (2026-12-11): un evento por cédula

Cada consulta se registra en `esart.auditoria_eventos`, la misma tabla inmutable de la pantalla de Auditoría:

| Columna | Valor |
|---|---|
| `usuario_id` | `null`: el usuario de Vulcano no es un usuario de ESART |
| `nombre_usuario` | `VULCANO:<X-Usuario-Origen>` (por ejemplo `VULCANO:jperez`) |
| `numero_documento_consultado` | La cédula consultada, entregada o encontrada |
| `direccion_ip` | IP del servidor de Vulcano |
| `detalle` | `{ "sistema": "VULCANO", "usuario_origen", "id_peticion", "credencial", "ruta", "posicion_en_lote" }`. `credencial` es el nombre de la llave, nunca la llave |

| Ruta | Acción | Eventos | `resultado` |
|---|---|---|---|
| §4.1 verificar | `INTEGRACION_VERIFICACION` | 1 por cédula | `APTO`, `NO_APTO` o `NO_ENCONTRADO` |
| §4.2 lote | `INTEGRACION_VERIFICACION` | 1 por cédula del lote, con el mismo `id_peticion` | Igual |
| §5 buscar | `INTEGRACION_BUSQUEDA_PADRON` | 1 por persona devuelta; 1 sin cédula si no hubo resultados | `ENCONTRADO` o `SIN_RESULTADOS`. El texto buscado va en `detalle.texto_buscado` |
| §6 revisar | `INTEGRACION_REVISION_PADRON` | 1 por cédula | `ACTIVO`, `INACTIVO` o `NO_ENCONTRADO` |
| §7 disparos | `INTEGRACION_DISPAROS` | 1 por entrega, corrección o anulación | `RECIBIDO`, `SIN_CAMBIOS`, `CORREGIDO`, `ANULADO` o `RECHAZADO`. En una corrección, `detalle` lleva el antes y el después |
| Cualquiera | `INTEGRACION_ACCESO_DENEGADO` | 1 por petición rechazada con 401 o 403 | `NO_AUTENTICADO` o `SIN_PERMISO` |

- Así, el filtro por cédula de la pantalla de Auditoría responde "quién de Vulcano consultó esta cédula", sin cambios.
- Si la auditoría no se puede escribir, la petición falla con **500** (misma regla de ESART: una consulta sin
  registro no se responde).
- **Volumen estimado:** con los volúmenes del requerimiento (§5 de Vulcano), entre decenas de miles y unos cientos de
  miles de eventos al día en picos. Antes de producción hay que revisar el espacio en disco del servidor y definir con
  el responsable de la Ley 1581 cuánto tiempo se conservan.

---

## 10. Cambios en ESART para implementar este contrato (referencia, no es parte del contrato)

Implementado en la rama `INT-01-integracion-vulcano` (migración `p0028_integracion_vulcano`):
`rutas/integracion.py`, `servicios/integracion.py`, `seguridad/integracion.py`, `herramientas/llaves_integracion.py`
y `pruebas/test_integracion_vulcano.py`. Queda pendiente el punto 4 (certificado y publicación en el servidor).

1. **Migración nueva** con:
   - `esart_ref.credenciales_integracion`: sistema, nombre, huella SHA-256, alcances, IP permitidas, activa, creada,
     usada por última vez, revocada.
   - `esart.disparos_atribuidos`: sistema de origen, `id_registro` (único por sistema), `personal_militar_id`, tipo,
     modelo, calibre y número de serie del sistema, fecha, cantidad, naturaleza, sigla y nombre de unidad tal como
     llegan, `unidad_militar_id` conciliada (opcional), versión, estado (`VIGENTE` / `ANULADO`), motivo de anulación,
     `recibido_en`, `actualizado_en`. La tabla vieja `esart.artillero_disparos` no se toca.
   - Las acciones `INTEGRACION_*` de §9 en el CHECK de `auditoria_eventos.accion`.
2. **Comando de administración** `python -m herramientas.llaves_integracion crear | listar | revocar`. Muestra la llave una
   sola vez. Más adelante podría ir en una pantalla de Administración, protegida con TOTP.
3. **Evaluación por lote** de la regla de habilitación en una sola consulta SQL, que reutiliza la de los listados
   (`servicios/habilitacion.py`) para no duplicar la regla.
4. **Servidor:** certificado TLS interno y publicación de `/api/integracion` por la intranet con HTTPS. La lista de IP
   la registra quien administre el servidor.
5. **Pruebas:** autenticación (llave mala, revocada, IP no permitida, alcance faltante), límites, datos mínimos de
   cada respuesta, idempotencia y versiones de los disparos, y un evento de auditoría por cédula.

Fuera de este contrato y pendientes como historias de ESART: el **evaluador COOFU** y la **biblioteca de doctrina**
que pasan de Vulcano a ESART (su §3.1), y mostrar los disparos atribuidos en la hoja de vida.

---

## 11. Control de cambios

| Versión | Fecha | Cambio |
|---|---|---|
| 0.1 | 2026-12-11 | Borrador inicial, en respuesta al requerimiento de Vulcano v0.3. Decidido: intranet con HTTPS y certificado interno, tabla nueva para los disparos y un evento de auditoría por cédula |
