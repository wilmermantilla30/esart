# Firma electrónica desde el celular

Certificaciones y oficios remisorios se firman con la **rúbrica dibujada en el celular** del firmante
autorizado y se confirman con su **código TOTP de ESART** desde la plataforma web. FastAPI
superpone la rúbrica en la página seleccionada y conserva el borrador como versión 1. La evidencia
incluye huellas, consentimiento, desafío TOTP y auditoría encadenada. La firma es electrónica simple.

## 1. Flujo

1. En **Personal militar → Verificar artillero**, elige el tipo de documento y el firmante. Pulsa
   **Generar PDF y código QR**. El QR vence en 15 minutos.
2. El firmante escanea el QR, dibuja en el celular y pulsa **Enviar rúbrica**. Puede consultar el
   borrador desde el enlace del celular.
3. ESART confirma la recepción y abre el visor si la sesión pertenece al firmante asignado.
   Si otra persona generó el QR, esa persona ve el aviso de recepción y puede compartir **Ubicar
   firma** con el firmante, quien entra con su propia cuenta. La rúbrica aparece
   sobre el borrador. Elige página, arrástrala hasta la línea de firma y ajusta el tamaño. Las
   flechas del teclado también permiten moverla. Pulsa **Confirmar ubicación**.
4. Acepta la declaración y escribe el código del autenticador ESART. Si el código falla, reintenta
   con la misma ubicación. **Reubicar firma** permite ajustar la posición antes de firmar.
5. Descarga el PDF firmado. La aplicación comprueba que conserva el número de páginas del borrador.

## 2. Quién puede hacer qué

| Acción | Requisito |
|---|---|
| Pedir la firma y ver su estado | Permiso **PERSONAL_VERIFICAR** (leer). Solo quien creó la solicitud ve su estado, salvo FIRMA_DOCUMENTOS. |
| Firmar | Tener una **autorización vigente** en `esart_firma.autorizaciones_firmantes` para ese tipo de documento **y** el autenticador TOTP de ESART **activo**. |
| Autorizar firmantes | Permiso **FIRMA_DOCUMENTOS** (crear). Desde la misma ventana **Firmar desde el celular**: si no hay firmantes se abre el formulario (usuario, cargo y «también para el otro tipo»); si ya hay, con el enlace **Autorizar otro firmante**. Solo se pueden elegir usuarios con el autenticador activo. API: `GET /api/firma/candidatos` y `POST /api/firma/autorizaciones`. |

Autorizar al Director desde la API (con sesión de administrador y CSRF):

```json
POST /api/firma/autorizaciones
{ "usuario_id": 12, "tipo": "CERTIFICACION", "cargo": "Director de la Escuela de Artillería" }
```

Hay que repetirlo con `"tipo": "OFICIO_REMISORIO"` si también firma oficios. El nombre del firmante sale
de Personal militar cuando su usuario tiene la cédula registrada. Para revocar una autorización todavía
no hay pantalla (columna `revocado_en`).

## 3. Seguridad

- **Token del QR:** 256 bits aleatorios, un solo uso, vence en 15 minutos. La base solo guarda su
  sha256, y los logs lo ocultan (`[TOKEN_FIRMA_OCULTO]`).
- **Identidad:** el código TOTP del firmante pasa por el mismo servicio de ESART: límite de intentos,
  protección contra reutilización del código y auditoría de los intentos fallidos. Un código inválido
  responde 422 en la web. El
  TOTP heredado de `esart_firma` sigue bloqueado.
- **Integridad:** el consentimiento sella el sha256 del borrador que el firmante revisó. El borrador
  se verifica contra su hash antes de mostrarlo y de firmarlo. El PDF final, la rúbrica y el borrador
  quedan como evidencias inmutables con su hash.
- **Rúbrica:** solo PNG, con tamaño y dimensiones acotados y trazo obligatorio. Se re-codifica para
  eliminar los metadatos.
- **Celular sin sesión:** las rutas `/api/firma-movil/*` no usan cookies, por eso no aplica CSRF. Las
  protege el token. La aprobación requiere la sesión web del firmante y su TOTP.

## 4. Registro en la base (`esart_firma`)

| Paso | Registros |
|---|---|
| Pedir firma | `documentos` (PENDIENTE_FIRMA) + `versiones_documento` v1 (borrador) + evidencia PDF_ORIGINAL + `solicitudes_firma` (sobre el documento) + evento `FIRMA_SOLICITADA` |
| Abrir QR | `solicitudes_firma.estado` = ABIERTA (`abierta_en`); vencida → EXPIRADA |
| Firmar | `desafios_autenticacion` (FIRMAR, validado y consumido) → `consentimientos_firma` (hash del borrador) → `versiones_documento` v2 (PDF firmado) → `firmas_certificado` (RUBRICA_ELECTRONICA, hashes de rúbrica y PDF) → solicitud APROBADA, documento FIRMADO (`version_actual` = 2) → evento `DOCUMENTO_FIRMADO` + evidencias RUBRICA y PDF_FIRMADO |

Los archivos (borrador, rúbrica y PDF firmado) se guardan en `DIRECTORIO_DOCUMENTOS_PRIVADOS`, nunca
en una carpeta pública.

## 5. Requisitos para usarlo

**"Firma documental" en la malla de permisos.** El componente `FIRMA_DOCUMENTOS` lo crea p0018, pero
se puede agregar antes con un script independiente e idempotente (como postgres):

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U postgres -d esart_db -f propuestas\componente_firma_documentos.sql
```

Después aparece en *Administración → Malla de permisos*, para habilitarlo por rol o por usuario:

- **Leer:** ver todas las solicitudes y descargar cualquier documento firmado.
- **Crear:** autorizar firmantes.

Por defecto lo tiene solo ADMINISTRADOR. p0018 detecta que el componente ya existe y no lo duplica
ni cambia lo que se haya ajustado en la malla.

Habilitar el componente **no** convierte a nadie en firmante: el firmante necesita una autorización
vigente (con su cargo) y su autenticador activo.

**Sin p0018 y p0019** la ventana muestra "La firma desde el celular aún no está habilitada en la base
de datos (faltan las migraciones p0018 y p0019)" (503 `FIRMA_NO_DISPONIBLE`), en lugar de un error
interno. El log del backend indica la causa (`SIN_ESQUEMA_O_USAGE`, `SIN_P0018` o `SIN_P0019`).


1. **Migraciones p0018 y p0019** aplicadas. p0019 solo concede permisos a la API sobre la cadena de
   firma; ninguna de las dos se ha ejecutado en `esart_db` (ver
   `ESART_P0018_CONCILIACION_DEFINITIVA.md`).
2. En `backend/.env`:
   ```
   DOCUMENTOS_PERSISTENCIA_HABILITADA=true
   URL_BASE_FIRMA_MOVIL=http://<IP-del-PC-en-la-WiFi>:4200
   ```
   La IP sale de `ipconfig` (adaptador WiFi), por ejemplo `http://192.168.1.50:4200`. Sin esta
   variable, el QR usa la dirección del navegador y avisa si es `localhost`, que el celular no puede
   abrir.
3. **Frontend accesible en la red WiFi** (el backend sigue solo en 127.0.0.1; el proxy de Angular
   reenvía `/api`):
   ```powershell
   npx ng serve --proxy-config proxy.conf.json --host 0.0.0.0
   ```
   Si Windows lo pregunta, permitir el puerto 4200 en el firewall para redes privadas. El celular y el
   PC deben estar en la **misma red WiFi**.
4. El firmante debe tener activo su autenticador de ESART y una autorización vigente.

## 5b. Aplicar en esart_db (SQL manual de p0018 + p0019)

`backend/propuestas/p0018_p0019_firma_manual.sql` aplica p0018 y p0019 como postgres. Sale de las
propias migraciones (`herramientas/generar_sql_p0018_p0019.py`) y conserva sus guardas:

- **Una sola transacción.** Si algo falla, se revierte todo.
- **Antes de cambiar nada:**
  - si ya se ejecutó, aborta ("No se ejecuta dos veces");
  - si alguna de las 21 tablas heredadas no coincide exactamente con el inventario, aborta;
  - si el TOTP o las sesiones heredadas tienen datos, aborta.
- **Al final:** comprueba que los conteos, los 5 roles y los 8 permisos sigan idénticos.
- **No toca `esart.alembic_version`.** La base sigue marcando p0014, porque p0015 y p0016 también se
  aplicaron a mano y p0017 no está aplicada.

Pasos (desde la carpeta `backend`):

1. **Respaldo** (pide la contraseña de postgres; guardarlo fuera del repositorio):
   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe" -h 127.0.0.1 -U postgres -d esart_db -Fc -f "$env:USERPROFILE\esart_db_antes_p0018.dump"
   ```
2. **Script:**
   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -X -h 127.0.0.1 -U postgres -d esart_db -f propuestas\p0018_p0019_firma_manual.sql
   ```
   Hay que ver `COMMIT`. Al final, `tablas_esart_firma = 23`, `roles_firma = 5` y
   `permisos_firma = 8`. Si sale `ERROR: p0018 abortada sin cambios: ...`, no se cambió nada; el
   mensaje dice qué tabla o condición no coincide.
3. **`backend/.env`:** `DOCUMENTOS_PERSISTENCIA_HABILITADA=true` y `URL_BASE_FIRMA_MOVIL=http://<IP>:4200`.
4. **Reiniciar el backend.** La ventana de firma ya no muestra "aún no está habilitada".
5. **Autorizar al firmante** con `POST /api/firma/autorizaciones`; debe tener su autenticador activo.

Si hubiera que volver atrás, restaurar el respaldo del paso 1 (con el backend detenido):

```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" -h 127.0.0.1 -U postgres -d esart_db --clean --if-exists "$env:USERPROFILE\esart_db_antes_p0018.dump"
```

Probado con `herramientas/probar_sql_p0018_p0019_aislada.py`: con psql como superusuario, sobre una
copia en p0016 con el esquema heredado (5 roles y 8 permisos). **34/34 comprobaciones**:

- aplicación normal sin cambios en los datos heredados;
- flujo completo de firma sobre la base resultante;
- segunda ejecución abortada;
- estructura distinta abortada sin crear nada;
- componente agregado antes, respetando la malla.

## 6. API

| Ruta | Descripción |
|---|---|
| `GET /api/firma/firmantes?tipo=` | Firmantes vigentes `[{autorizacion_id, usuario_id, nombre, cargo, tipo}]` |
| `POST /api/firma/solicitudes` | `{cedula, tipo, autorizacion_id}` → 201 `{solicitud_id, documento_id, url_firma, url_publica_configurada, expira_en, firmante, cargo}`. 409 `FIRMANTE_SIN_AUTENTICADOR`; 422 `FIRMANTE_NO_AUTORIZADO`; 503 `ALMACENAMIENTO_NO_DISPONIBLE` |
| `GET /api/firma/solicitudes/{id}` | `{estado, estado_documento, documento_id, expira_en, firmante, cargo}` |
| `GET/POST /api/firma/autorizaciones` | Listar o conceder autorizaciones (FIRMA_DOCUMENTOS) |
| `GET /api/firma-movil/{token}` | Resumen para el celular (marca ABIERTA o EXPIRADA). 404 si el enlace no es válido |
| `GET /api/firma-movil/{token}/pdf` | Borrador verificado (`inline`). 409 `SOLICITUD_CERRADA` |
| `POST /api/firma-movil/{token}/firmar` | `{rubrica_png}` → `{estado: RECIBIDA}`. 422 `RUBRICA_VACIA` o `RUBRICA_INVALIDA`; 409 `SOLICITUD_CERRADA` o `RUBRICA_YA_RECIBIDA` |

El PDF firmado se descarga con `GET /api/verificar/documentos/{documento_id}/archivo`, que entrega la
versión actual.

## 7. Pruebas

- `backend/herramientas/probar_firma_movil_aislada.py`: PostgreSQL efímero, Alembic hasta p0019 y
  servicios reales como `esart_aplicacion`, con un TOTP real generado desde el secreto. **25/25
  comprobaciones**:
  - autorizaciones;
  - firmante sin autenticador y autorización de otro tipo;
  - token guardado solo como hash;
  - apertura y borrador;
  - sin aceptación, rúbrica vacía y TOTP inválido (auditado);
  - firma correcta;
  - token reutilizado y enlace vencido;
  - estado visible solo para su creador;
  - versiones 1 y 2 con hash;
  - texto del PDF final;
  - consentimiento con el hash del borrador;
  - desafío, firma y evidencias;
  - auditoría encadenada verificable.
- `backend/pruebas/test_firma_movil.py`: validación de rúbricas, hash del token, ocultamiento del
  token en los logs, datos del documento ida y vuelta, y PDF con rúbrica.
- Frontend: `solicitud-firma.spec.ts` (QR, consulta de estado y descarga) y `firma-movil.spec.ts`
  (lienzo y envío de la rúbrica) y `firma-web.spec.ts` (ubicación y reintento de TOTP).

## 8. Límites y pendientes

- Firma **electrónica simple** (rúbrica + TOTP + evidencias). Para validez de firma digital
  certificada haría falta PAdES con un certificado X.509 de la Escuela: la tabla `firmas_certificado`
  ya admite el método `PAdES`.
- Autorizar firmantes se hace desde la ventana de firma; revocarlos todavía no tiene pantalla.
## Firma desde la plataforma web

El rectángulo se expresa mediante fracciones de la página visible, desde su esquina superior izquierda. La resolución y el zoom del visor no forman parte del contrato. La confirmación temporal está firmada por el servidor y vinculada al firmante, su sesión, la solicitud, la versión y las huellas SHA-256 del borrador y la rúbrica recibida. Caduca junto con la solicitud. El backend vuelve a validar los vínculos y los permisos al bloquear la solicitud para aplicar la firma. La aprobación y las escrituras en PostgreSQL se confirman juntas, con las comprobaciones y evidencias del flujo existente.

El flujo web añade una rúbrica visual sobre la página seleccionada del PDF original. El borrador guardado se mantiene como versión 1. El PDF firmado, la rúbrica, el desafío TOTP consumido y el consentimiento quedan asociados a la solicitud. El evento de auditoría incluye el firmante, la ubicación y las huellas. El TOTP y la confirmación temporal quedan fuera de la auditoría. El sellado visual no equivale a crear una firma criptográfica PDF. Este flujo usa las revisiones p0018 y p0019 existentes y no añade una migración.

La primera rúbrica válida queda asociada a la solicitud en el almacén privado. Reenviar la misma imagen es idempotente. La copia temporal se retira después de confirmar la firma. Los archivos de solicitudes abandonadas quedan en `rubricas-pendientes` y requieren la política de limpieza del almacén.

El sondeo de la ventana QR distingue la solicitud abierta de la rúbrica recibida con el campo `rubrica_recibida`. Este campo se obtiene del almacén privado sin cambiar los estados de PostgreSQL. `puede_ubicar` identifica la transición automática para el firmante asignado. Ante un fallo temporal de conexión, el sondeo reintenta.

Los endpoints autenticados son `GET /api/firma/solicitudes/{id}/web`, `GET /api/firma/solicitudes/{id}/pdf`, `POST /api/firma/solicitudes/{id}/ubicacion` y `POST /api/firma/solicitudes/{id}/firmar`. La descarga firmada usa `/pdf?firmado=true`. Se mantienen la sesión y la protección CSRF en las operaciones que escriben.

Desde `backend`, `python herramientas/probar_firma_movil_aislada.py` verifica TOTP, autorización e integridad en un PostgreSQL efímero. La prueba sigue el QR desde el envío hasta la aprobación en web.

### Dependencias PDF y arranque

ReportLab genera el borrador y dibuja la capa transparente de la rúbrica. La firma web necesita además abrir el PDF existente, contar sus páginas, leer su recorte y rotación y fusionar la capa en una sola página conservando el contenido de las demás. `pypdf`, fijado en `backend/requirements.txt`, realiza esas operaciones en FastAPI. PDF.js se usa en el navegador para la vista previa. [ReportLab, lectura de PDF existentes](https://docs.reportlab.com/developerfaqs/#215-does-reportlab-support-reading-pdfs) · [pypdf, estampado de páginas](https://pypdf.readthedocs.io/en/stable/user/add-watermark.html)

Desde `backend`, comprueba las versiones y arranca con el mismo intérprete:

```powershell
& '.\.venv\Scripts\python.exe' -m pip show reportlab pypdf
& '.\.venv\Scripts\python.exe' -m uvicorn aplicacion.principal:aplicacion --host 127.0.0.1 --port 8081
```

Si aparecen `FIRMA_WEB_NO_DISPONIBLE` en la API y `FIRMA_PDF_DEPENDENCIA_AUSENTE` en el registro, comprueba el intérprete que arrancó Uvicorn. El `.venv` de la raíz y `backend/.venv` son entornos distintos. Sincroniza las dependencias del intérprete de arranque con `& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt`. El arranque de FastAPI y el envío de la rúbrica por QR pueden funcionar antes de cargar `pypdf`. La firma web posicionada responde `503 FIRMA_WEB_NO_DISPONIBLE` al intentar confirmar o aplicar la ubicación en un entorno que carezca de esa dependencia.


Angular descarga el borrador como `Blob` y verifica que contenga una cabecera PDF antes de abrirlo.
El worker de PDF.js se compila con Angular como JavaScript, junto con la versión compatible del
visor. Si falla la descarga, la apertura o el renderizado de una página, el asistente permite
reintentar con la misma rúbrica recibida.
