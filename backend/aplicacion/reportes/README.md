# Reportes PDF de ESART

El módulo genera diplomas, certificaciones de habilitación y oficios remisorios con ReportLab. Los generadores reciben datos ya preparados por el servicio y entregan bytes en memoria. Las rutas existentes se encargan de la autenticación, los permisos, la auditoría y, cuando corresponde, la persistencia del documento.

## Arquitectura

| Archivo | Responsabilidad |
| --- | --- |
| `comun.py` | Resuelve el código solicitado en `REPORTES` y entrega `(pdf, nombre_archivo)`. |
| `maestro.py` | Fachada pública que reexporta el núcleo y las herramientas PDF. Mantiene las importaciones y la consola existentes. |
| `diploma.py` | Diploma en carta horizontal con marco. Usa el curso aprobado más reciente. |
| `certificacion.py` | Certificación en carta vertical con ficha, resultado, criterios y tablas. |
| `oficio_remisorio.py` | Oficio en carta vertical dirigido al comandante, con resultado, motivos y anexos. |
| `ejemplos.py` | Datos ficticios y comando de consola para probar los formatos. |
| `nucleo/contratos.py` | Datos de entrada, serialización del documento y errores compartidos. |
| `nucleo/geometria.py` y `nucleo/pagina.py` | Unidades, dimensiones, orientación, márgenes y área disponible. |
| `nucleo/texto.py`, `nucleo/colores.py` e `nucleo/imagenes.py` | Configuración tipográfica, color RGB y paleta, y validación de imágenes en memoria. |
| `motores/base.py` | Contrato pequeño que recibe contenido y opciones específicas y devuelve bytes. |
| `motores/pdf/motor_pdf.py` | Paginación, metadatos, decoración por página y salida PDF en memoria con ReportLab. |
| `motores/pdf/texto.py` y `motores/pdf/recursos.py` | Conversión a elementos de ReportLab. Incluye tipografía, imágenes, tablas y figuras de lienzo. |
| `motores/pdf/generador.py` | Generador base con estilos y decoración opcionales. Cada subclase elige su página. |
| `nucleo/posicion.py` y `motores/pdf/posicion.py` | Regiones relativas, distribución y herramientas de dibujo desde un origen superior izquierdo. |
| `motores/pdf/paginas.py` | Composición por secciones libres o de flujo. Reserva regiones para encabezado, pie y laterales. |
| `diseno_esart.py` | Adaptadores visuales históricos opcionales. La identidad textual se mantiene en `identidad_esart.py`. |
| `nucleo/tablas.py`, `motores/pdf/decoracion.py` y `motores/pdf/firmas.py` | Configuración de celdas, decoradores y composición visual de firmas con opciones explícitas. |

El flujo de generación es **FastAPI, servicio de firma o consola → `comun.py` → generador especializado → fachada `maestro.py` → composición y motor PDF → bytes**. El motor consume modelos del núcleo y el núcleo puede importarse sin cargar ReportLab. Cada generación construye su propio contenido, estilos y lienzo.

Las importaciones públicas anteriores desde `maestro.py` y `comun.py`, y la función `generar(datos)` de cada generador, siguen disponibles como adaptadores. Los códigos de documento, el retorno `(bytes, nombre_archivo)`, el JSON almacenado y el flujo de firma se conservan.

La fachada carga el perfil ESART únicamente cuando se pide una herramienta histórica. Los tres documentos actuales declaran su página, estilos, colores, franja y firma visual mediante parámetros explícitos. El generador base empieza con un diccionario de estilos vacío y sin decorador. Los métodos históricos `estilos()`, `tabla()`, `bloque_firma()` y `construir_pdf()` siguen disponibles para quien elija el diseño institucional.

### Diseñar las partes de un documento

- Usa `self.crear_estilo(fuente="Times-Roman", tamano=11, color="#17365D")` en una subclase. Las claves de `configurar_estilos()` las decide el documento. `self.crear_color()` es opcional porque el motor acepta HEX y `ColorRGB` directamente.
- Devuelve `self.crear_decoracion(dibujar)` desde `decorar_paginas()`. La función recibe un `LienzoPagina` y el número de página. Puedes dibujar varios escudos, texto, figuras o un pie, respetando el área reservada para el flujo. Para que el motor reserve las regiones, usa `SeccionPDF`.
- En `tabla_personalizada()`, pasa `estilos_celdas` como una secuencia de `(inicio, fin, EstiloCeldas(...))`. Cada rango admite fuente, tamaño, fondo, texto, borde, alineación y relleno. Las reglas nativas siguen disponibles en `reglas`, se aplican después y pueden sobrescribir esas opciones. Para celdas con ajuste de texto, usa `tabla_con_texto()`.
- Coloca `representar_firma()` en el lugar deseado dentro del flujo. Indica el nombre, grado si aplica, cargo, estilos, dimensiones y alineación de la rúbrica y, opcionalmente, línea, separación y texto adicional. Para una posición absoluta compón los mismos elementos con `LienzoPagina`. Esta representación visual mantiene separado el servicio de firma.

```python
from aplicacion.reportes.maestro import EstiloCeldas, estilo_texto, representar_firma, tabla_personalizada

tabla = tabla_personalizada(
    [["Resultado", "APTO"]],
    anchos=[105, 90],
    estilos_celdas=(
        ((0, 0), (0, 0), EstiloCeldas(fuente="Helvetica-Bold", fondo="#E6F4FA", relleno=6)),
        ((1, 0), (1, 0), EstiloCeldas(color="#15803D", alineacion="centro", borde="#DCE4EA")),
    ),
)
letra_firma = estilo_texto(fuente="Times-Italic", tamano=11, color="#17365D")
firma = representar_firma(
    nombre="CR Ana Pérez",
    cargo="Directora",
    estilo_nombre=letra_firma,
    estilo_cargo=letra_firma,
    linea="__________________",
    espacio=10,
)
```

## Crear un PDF en blanco y componerlo por coordenadas

```python
from aplicacion.reportes.maestro import SeccionPDF, crear_pagina, renderizar_paginas

portada = crear_pagina(ancho=21.59, alto=27.94, unidad="cm", color_fondo="#FFFFFF")


def dibujar(lienzo, numero):
    lienzo.agregar_rectangulo(
        x=2,
        y=3,
        ancho=17,
        alto=2,
        unidad="cm",
        color_fondo="#E8F0F8",
        color_borde="#17365D",
        grosor_borde=1,
        radio=0.2,
    )
    lienzo.agregar_texto(
        "Certificación",
        x=2,
        y=3,
        ancho=17,
        alto=2,
        unidad="cm",
        fuente="Helvetica-Bold",
        tamano=18,
        color="#17365D",
        alineacion="centro",
        alineacion_vertical="medio",
    )
    lienzo.agregar_linea(x1=2, y1=5.5, x2=19, y2=5.5, unidad="cm", color="#17365D")


pdf = renderizar_paginas([SeccionPDF(portada, libre=dibujar)], titulo="Certificación")
```

En `LienzoPagina`, `x` crece hacia la derecha e `y` hacia abajo desde la esquina superior izquierda de la región. Usa `pt`, `mm`, `cm` o `in` en cada llamada. Tamaño de fuente, interlineado y grosor de trazos se expresan en puntos. `subregion()` permite posiciones relativas y margen interno. `distribuir(columnas=2, separacion=1, unidad="cm")` devuelve dos regiones alineadas con separación. Si el recuadro, un elemento o su giro exceden la región, se devuelve un error. Los elementos se superponen en el orden en que los dibujas.

Para un escudo, logo, fondo o rúbrica, usa `lienzo.agregar_imagen(datos=..., x=..., y=..., ancho=..., alto=...)`. También admite `archivo="escudo.png", raiz=directorio_autorizado`. La ruta debe ser relativa y su destino real debe quedar dentro de la raíz. Se puede mantener la proporción, centrar la imagen o ajustar su opacidad. El generador conserva el control de qué recursos se cargan.

Para una tabla fija, usa `lienzo.agregar_tabla(filas, x=..., y=..., anchos=[...], alto=..., reglas=[...])`. Para flujo multipágina, usa `tabla_personalizada()`. En ambos casos puedes suministrar reglas de tipografía, color, relleno, bordes y celdas combinadas de ReportLab. Para ubicar una firma, puedes componer texto, línea e imagen por coordenadas o usar `agrupar_firma(elementos)` para mantenerlos juntos dentro del flujo.

## Combinar composición libre con flujo

```python
from aplicacion.reportes.maestro import SeccionPDF, crear_pagina, estilo_texto, renderizar_paginas, texto

pagina_interior = crear_pagina(
    formato="A4",
    unidad="cm",
    margen_superior=3,
    margen_inferior=2,
    margen_izquierdo=2,
    margen_derecho=2,
)


def encabezado(lienzo, numero):
    lienzo.agregar_texto(
        f"Informe — página {numero}",
        x=2,
        y=0.8,
        ancho=17,
        alto=1.4,
        unidad="cm",
        fuente="Helvetica-Bold",
        color="#17365D",
    )


interior = SeccionPDF(
    pagina_interior,
    encabezado=encabezado,
    contenido=[texto("Contenido que continúa en el área útil.", estilo_texto(fuente="Times-Roman"))],
)
pdf = renderizar_paginas([SeccionPDF(portada, libre=dibujar), interior])
```

Cada sección tiene su formato y puede ocupar varias páginas en modo automático. El flujo usa el área útil y las llamadas absolutas pueden ocupar los márgenes reservados mediante `encabezado`, `pie`, `lateral_izquierdo` y `lateral_derecho`. El decorador `fondo` opera sobre toda la página y se dibuja antes del resto. En modo libre, el callback `libre` dispone del área útil. Para mantener separados ambos modos dentro de la misma página, una sección con flujo usa las zonas reservadas.

## Contrato del motor

`MotorDocumento[Contenido, Configuracion]` solo exige `renderizar(contenido, configuracion) -> bytes`. `MotorPDF` recibe elementos de ReportLab y un `OpcionesPDF` con página, metadatos y decorador. `renderizar_pdf()` es el adaptador compatible para las llamadas existentes.

```python
from aplicacion.reportes.maestro import ConfiguracionPagina, MotorPDF, OpcionesPDF, estilo_texto, texto

opciones = OpcionesPDF(pagina=ConfiguracionPagina(formato="A4"), titulo="Constancia")
pdf = MotorPDF().renderizar([texto("Contenido", estilo_texto())], opciones)
```

Las reglas de división de filas, las celdas combinadas, los `Flowable` y el lienzo son propios de PDF. Cuando se implemente PPTX, su motor podrá reutilizar datos, unidades, colores y validación de recursos, con su propio contenido y opciones de diapositiva. El contrato carece de operaciones obligatorias de página, tabla o lienzo. PPTX queda como evolución futura y esta versión solo ofrece PDF.

## Usar los generadores

Desde el backend, pasa el `DatosDocumento` preparado y autorizado por el servicio. La opción acepta minúsculas y espacios alrededor.

```python
from aplicacion.reportes.comun import generar_documento

pdf, nombre = generar_documento("CERTIFICACION", datos)
```

Si ya conoces el documento y solo requieres sus bytes, usa su clase directamente.

```python
from aplicacion.reportes.certificacion import GeneradorCertificacion
from aplicacion.reportes.diploma import GeneradorDiploma
from aplicacion.reportes.oficio_remisorio import GeneradorOficioRemisorio

certificacion_pdf = GeneradorCertificacion().generar(datos)
oficio_pdf = GeneradorOficioRemisorio().generar(datos)
# Requiere al menos un curso aprobado en datos.cursos.
diploma_pdf = GeneradorDiploma().generar(datos)
```

`DatosDocumento` contiene la identidad autorizada del artillero, el resultado, el número, la fecha y el emisor. Sus listas admiten `CursoDocumento`, `CriterioDocumento` y `ReentrenamientoDocumento`. Un `FirmaDocumento` opcional incluye la rúbrica PNG validada, el firmante, el cargo, la fecha y el código de verificación. `datos_a_json()` conserva la estructura almacenada sin la firma. `datos_desde_json()` reconstruye los datos y puede adjuntar una firma validada para regenerar el PDF.

Un código desconocido genera `ReporteDesconocido` al llamar al coordinador. Un diploma sin cursos aprobados genera `DocumentoNoDisponible`, que la ruta HTTP traduce a 409. La validación HTTP mantiene su respuesta 422 para opciones inválidas.

## Usar las herramientas compartidas

| API | Uso |
| --- | --- |
| `ConfiguracionPagina` | Carta, oficio de 8.5 × 14 pulgadas, A4 o par de dimensiones personalizadas. Selecciona orientación y márgenes. `dimensiones`, `margenes` y `area_util` devuelven puntos PDF. |
| `estilo_texto()` y `texto()` | Familia estándar, tamaño, color, alineación, interlineado y espacios. Los párrafos fluidos ajustan las líneas. `texto()` escapa caracteres especiales, conserva saltos de línea y admite negrita, cursiva y subrayado. |
| `GeneradorDocumentoBase.parrafo()` | Párrafos con marcado interno de ReportLab. Llama a `escapar()` antes de interpolar cualquier dato. |
| `ColorRGB` y `normalizar_color()` | Conversiones independientes del motor entre HEX, RGB/RGBA de 8 bits y canales normalizados. |
| `color_pdf()` | Adapta los colores del núcleo a ReportLab. También acepta colores de ReportLab para mantener compatibilidad. |
| `imagen()` | Recibe bytes PNG o JPEG, valida el contenido y mantiene la proporción dentro del ancho y alto máximos. Lanza `ValueError` si el formato o los datos son inválidos. |
| `tabla_personalizada()` | Filas, anchos, alturas, reglas de ReportLab y encabezados repetidos por página. Usa `texto()` para celdas con ajuste de línea y `SPAN` para combinar celdas. `tabla()` aplica el estilo institucional existente. |
| `LienzoDocumento` | Dibuja rectángulos, líneas y círculos. `colocar()` sitúa párrafos o imágenes, permite rotación y rechaza elementos que exceden el recuadro antes del giro. |
| `renderizar_pdf()` | Renderiza una secuencia de elementos de ReportLab. Acepta un callback de decoración por página y `salto_pagina()` como elemento de contenido. |

Los márgenes explícitos y las dimensiones personalizadas se interpretan en la unidad de `ConfiguracionPagina` (`pt`, `mm`, `cm` o `in`). Las primitivas de ReportLab y `LienzoDocumento` trabajan en puntos desde la esquina inferior izquierda. Para una posición relativa al área útil, suma a las coordenadas el margen izquierdo e inferior. Usa `decorar_paginas()` para insertar encabezados, pies, fondos, logotipos y el número de página. En el callback, `documento.page` es la página actual.

### Colores personalizados

```python
from aplicacion.reportes.maestro import ColorRGB, estilo_texto, normalizar_color, texto

fondo = ColorRGB.desde_hex("#E6F4FA80")  # #RRGGBBAA
borde = ColorRGB.desde_rgb(23, 54, 93)
blanco = normalizar_color((255, 255, 255))
aviso = texto("APTO", estilo_texto(color=ColorRGB(0.1, 0.5, 0.2)))
assert fondo.a_rgba() == (230, 244, 250, 128)
assert borde.a_hex() == "#17365D"
```

Usa esos valores directamente en `agregar_texto(color=...)`, `agregar_rectangulo(color_fondo=..., color_borde=...)` o `crear_pagina(color_fondo=...)`. El PDF admite opacidad de 0 a 1 mediante `ColorRGB`, alfa HEX/RGBA o el parámetro `opacidad` de `normalizar_color()`. Las tuplas cuyos canales están todos entre 0 y 1 conservan su interpretación normalizada. Para expresar bytes como `(1, 0, 0)` sin ambigüedad usa `ColorRGB.desde_rgb(1, 0, 0)`. Las conversiones a bytes redondean al valor más cercano. La paleta opcional vive en `paletas.py` y `color_institucional()` conserva el acceso histórico para los documentos existentes.

```python
from aplicacion.reportes.maestro import ConfiguracionPagina, estilo_texto, renderizar_pdf, texto

pagina = ConfiguracionPagina(
    formato="A4",
    orientacion="vertical",
    unidad="mm",
    margen_superior=22,
    margen_inferior=20,
    margen_izquierdo=20,
    margen_derecho=20,
)
titulo = estilo_texto(fuente="Helvetica-Bold", tamano=16, alineacion="centro", color="#0B5D7A")
pdf = renderizar_pdf([texto("Constancia\nSegunda línea", titulo)], pagina, titulo="Constancia")
```

Obtén las imágenes desde recursos confiables o desde servicios que validen las cargas. El maestro acepta las fuentes PDF estándar y las que la aplicación haya registrado previamente en ReportLab. Los datos de entrada no determinan rutas de archivos ni de fuentes.

## Agregar un documento

1. Crea, por ejemplo, `constancia.py` y hereda de `GeneradorDocumentoBase`. Define un título y una configuración de página propia.
2. Implementa `construir_contenido(datos, estilos_documento)` y devuelve la lista de elementos. Puedes crear estilos en línea o devolver los tuyos desde `configurar_estilos()`. Para composición libre también puedes registrar una función `generar(datos)` que llame a `renderizar_paginas()` sin heredar de la clase base.
3. Registra la función fábrica en `REPORTES` de `comun.py`. Si quieres exponer el tipo por HTTP, añádelo también al contrato de opciones de la ruta y verifica cualquier permiso o regla de persistencia aplicable.

```python
# constancia.py
from aplicacion.reportes.maestro import GeneradorDocumentoBase, crear_pagina, estilo_texto


class GeneradorConstancia(GeneradorDocumentoBase):
    titulo = "Constancia"
    pagina = crear_pagina(formato="A4", orientacion="vertical", margen_superior=88)

    def construir_contenido(self, datos, estilos_documento):
        encabezado = estilo_texto(fuente="Helvetica-Bold", tamano=16, alineacion="centro")
        return [
            self.texto(self.titulo, encabezado),
            self.texto(datos.grado_y_nombre, estilo_texto(fuente="Times-Roman")),
        ]


def generar(datos):
    return GeneradorConstancia().generar(datos)
```

En `comun.py`, importa `constancia` y añade `"CONSTANCIA": Reporte("Constancia", "constancia", constancia.generar)` al registro.

## Consola y pruebas

Desde `backend`, con las dependencias instaladas:

```powershell
python -m aplicacion.reportes.maestro CERTIFICACION salida.pdf
python -m pytest pruebas/test_reportes_modulares.py pruebas/test_documentos_artillero.py pruebas/test_firma_movil.py
```

La consola usa datos de ejemplo. Las pruebas cubren despacho, tamaños, texto, imágenes proporcionales, aislamiento concurrente, firmas, paginación y el contrato HTTP simulado. Los casos HTTP contra PostgreSQL requieren `ESART_URL_BD_INTEGRACION`.

Durante la refactorización se compararon nueve salidas reproducibles con ReportLab en modo invariable, usando los mismos datos antes y después. Las salidas coincidieron byte por byte en los tres formatos, con y sin rúbrica, y con un conjunto ampliado de reentrenamientos que produce una certificación multipágina.

La fase de configuración libre repitió esa comparación sin diferencias. Pasaron 47 pruebas locales y dos pruebas HTTP en PostgreSQL aislado. Las nuevas regresiones cubren composición absoluta, controles de región, tamaños distintos por sección, superposición, rutas de imágenes autorizadas y convivencia de encabezado, pie y flujo. También se verificó que importar el núcleo y el contrato del motor no carga ReportLab y que `MotorPDF.renderizar()` produce los mismos bytes que la fachada para una misma composición.

La [auditoría técnica](AUDITORIA.md) detalla las correcciones posteriores y cómo ejecutar los dos casos HTTP en PostgreSQL aislado.
