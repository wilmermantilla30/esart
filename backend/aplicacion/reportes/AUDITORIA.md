# Auditoría técnica de reportes PDF

Fecha: 21 de noviembre de 2026.

## Estado de la arquitectura

| Área | Resultado |
| --- | --- |
| Coordinación | `comun.py` resuelve el código, llama al generador, prepara el nombre y expone adaptadores históricos. La presentación vive fuera del coordinador. |
| Núcleo y generadores | `maestro.py` contiene composición, formato, texto, imágenes y tablas. Diploma, certificación y oficio tienen clases y configuraciones de página propias. El membrete y la paleta institucional son reutilizables y cada clase puede sustituir sus estilos y su decoración. |
| Dependencias y reutilización | Al importar el núcleo no se cargan el coordinador ni los documentos especializados. Los adaptadores históricos resuelven sus importaciones al usarse. Las funciones `generar()` de cada módulo son adaptadores pequeños al contrato anterior. |
| Concurrencia | Cada llamada crea estilos, contenido y lienzo propios. El registro y las tablas de configuración son de solo lectura. Se probó compartir una instancia de certificación entre 24 solicitudes firmadas y sin firmar alternadas, además de mezclar los tres tipos desde el coordinador. |
| Extensión | Una clase de prueba `GeneradorConstancia` se incorporó mediante un registro de prueba y renderizó en A4. Para publicarla por HTTP también habría que ampliar el contrato de opciones de la ruta. |
| Compatibilidad | Se conservaron las importaciones públicas, las funciones `generar()`, el contrato `(bytes, nombre)`, la consola y los endpoints probados. Nueve PDF de referencia, incluidos los rubricados y la certificación multipágina, coincidieron byte por byte. |
| Firma e integridad | El servicio conserva sus pasos de autorización, consentimiento, validación de rúbrica y persistencia. La prueba de integridad guarda el PDF original y el rubricado, comprueba sus huellas al leerlos y detecta una modificación posterior. La auditoría no ejecutó todo el flujo móvil con PostgreSQL. |
| Seguridad de recursos | El texto externo entra escapado, las imágenes se reciben como bytes y las fuentes se eligen de las familias PDF estándar. El marcado interno de `parrafo()` sigue reservado para plantillas confiables. |

## Hallazgos reproducidos y correcciones

| Hallazgo | Corrección y verificación |
| --- | --- |
| Dos estilos de llamadas diferentes compartían el mismo objeto mutable de color. Las dimensiones personalizadas podían conservar una lista del llamador. | Se materializan colores por llamada y se congelan las dimensiones recibidas. La regresión modifica un estilo y la lista de origen y comprueba que los demás valores se conserven. |
| Una fila de criterios extensa superaba una página y provocaba `LayoutError`. | Las tablas de texto institucionales pueden dividir una fila entre páginas. La prueba conserva el marcador final de la fila. |
| La comprobación de cabecera admitía un JPEG truncado que fallaba durante el render. | Las imágenes se decodifican dentro de la validación. Se prueban bytes ausentes, una ruta inexistente y un JPEG truncado. La rúbrica previamente validada por el servicio conserva su ruta de renderizado. |
| El renderizador producía un PDF de cero páginas cuando recibía una lista vacía. | Devuelve `ErrorGeneracionDocumento` con un mensaje explícito. Una certificación o un oficio con datos opcionales vacíos siguen generándose. El diploma sigue requiriendo un curso aprobado. |
| Los errores de composición podían incluir datos internos al invocar el núcleo directamente. Los fallos de escritura de consola podían mostrar una traza y una ruta. | Los fallos de composición comprobados se devuelven con un mensaje controlado y la consola trata los errores de escritura. Se comprobó que HTTP devuelve `ERROR_INTERNO` sin reproducir el detalle ni auditar una generación fallida. |

## Riesgos y recomendaciones

- Tratar las listas de `DatosDocumento` como datos de solo lectura durante la generación. Pertenecen a cada solicitud. Su estructura se conserva por compatibilidad con el JSON almacenado y con el servicio de firma.
- Mantener `parrafo()` para marcado interno. Usar `texto()` para entradas externas y validar tamaño y contenido en el servicio que recibe las imágenes.
- Las pruebas HTTP con PostgreSQL verifican el endpoint y su auditoría con un rol capaz de cargar datos ficticios. Para verificar los permisos SQL de la cuenta de FastAPI o el flujo móvil completo se requieren pruebas separadas.

## Pruebas ejecutadas

- 42 pruebas locales aprobadas. Se omitieron dos casos HTTP por falta de URL en esa ejecución.
- Los dos casos omitidos se ejecutaron por separado y pasaron en PostgreSQL 18 aislado. El primer intento con `esart_aplicacion` falló al insertar datos de preparación en `esart.tipos_curso`. El segundo usó el propietario del clúster descartable y pudo cargar la prueba. La base operativa quedó fuera de ambas ejecuciones.
- Ruff pasó. Pytest mantuvo su advertencia de configuración de `pytest-asyncio`.

## Repetir los dos casos HTTP con PostgreSQL aislado

Desde `backend`, con PostgreSQL 18 y las dependencias del proyecto. El bloque reutiliza el laboratorio del repositorio, inicia un clúster desechable que escucha en loopback y usa su puerto aleatorio para todas las conexiones de prueba. La base llamada `esart_db` que usa la preparación inicial existe dentro de ese clúster. El fixture revierte la transacción externa al terminar cada caso y el laboratorio se detiene al salir.

```powershell
@'
import asyncio
import os
import sys

from herramientas.probar_p0018_aislada import Laboratorio, crear_base, ejecutar

lab = Laboratorio()
try:
    lab.iniciar()
    os.environ.update(
        ENTORNO="desarrollo",
        URL_BASE_DATOS="postgresql+asyncpg://esart_aplicacion:solo-laboratorio@127.0.0.1/esart_db",
    )
    asyncio.run(crear_base(lab, "p0028_restablecer_totp_admin"))
    entorno = {
        **os.environ,
        "ESART_URL_BD_INTEGRACION": lab.url("esart_migrador"),
        "DOCUMENTOS_PERSISTENCIA_HABILITADA": "false",
        "PYTHONIOENCODING": "utf-8",
    }
    codigo, salida = ejecutar(
        [sys.executable, "-m", "pytest", "pruebas/test_documentos_artillero.py", "-k", "test_endpoint", "-ra"],
        entorno=entorno,
        permitir_fallo=True,
    )
    print(salida)
    raise SystemExit(codigo)
finally:
    lab.detener()
'@ | .\.venv\Scripts\python.exe -X utf8 -
```

La URL ficticia de aplicación satisface la guarda de configuración al preparar las migraciones. El helper proporciona la conexión migradora al puerto efímero y el fixture HTTP inyecta la sesión de ese mismo laboratorio. La persistencia de PDF se desactiva para que los casos prueben la descarga y la auditoría sin escribir en el almacén privado del operador.
