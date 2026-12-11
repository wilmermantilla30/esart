"""Composición común de los PDF institucionales de ESART."""

from collections.abc import Callable

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, SimpleDocTemplate, Table

from aplicacion.reportes.identidad_esart import (
    CIUDAD as CIUDAD,
)
from aplicacion.reportes.identidad_esart import (
    ESCUELA as ESCUELA,
)
from aplicacion.reportes.identidad_esart import (
    ESCUELA_TEXTO as ESCUELA_TEXTO,
)
from aplicacion.reportes.identidad_esart import (
    FIRMANTE_CARGO as FIRMANTE_CARGO,
)
from aplicacion.reportes.identidad_esart import (
    FIRMANTE_NOMBRE as FIRMANTE_NOMBRE,
)
from aplicacion.reportes.identidad_esart import (
    INSTITUCION as INSTITUCION,
)
from aplicacion.reportes.identidad_esart import (
    LEMA as LEMA,
)
from aplicacion.reportes.identidad_esart import (
    SISTEMA as SISTEMA,
)
from aplicacion.reportes.motores.pdf.decoracion import crear_franja
from aplicacion.reportes.motores.pdf.firmas import representar_rubrica
from aplicacion.reportes.motores.pdf.motor_pdf import renderizar_pdf
from aplicacion.reportes.motores.pdf.recursos import tabla_con_texto
from aplicacion.reportes.motores.pdf.texto import color_pdf
from aplicacion.reportes.nucleo.contratos import DatosDocumento, FirmaDocumento
from aplicacion.reportes.nucleo.geometria import CENTIMETRO as cm
from aplicacion.reportes.nucleo.pagina import CARTA, ConfiguracionPagina
from aplicacion.reportes.nucleo.texto import fecha_corta
from aplicacion.reportes.paletas import COLORES_INSTITUCIONALES


def color_institucional(nombre: str) -> colors.Color:
    """Devuelve un color institucional nuevo, propio del consumidor."""
    return color_pdf(COLORES_INSTITUCIONALES[nombre])


def estilos() -> dict[str, ParagraphStyle]:
    """Estilos de párrafo compartidos por los tres documentos."""
    base = getSampleStyleSheet()
    normal = ParagraphStyle(
        "Normal",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=15,
        textColor=color_pdf("#000000"),
    )
    return {
        "normal": normal,
        "justificado": ParagraphStyle("Justificado", parent=normal, alignment=TA_JUSTIFY),
        "centro": ParagraphStyle("Centro", parent=normal, alignment=TA_CENTER),
        "izquierda": ParagraphStyle("Izquierda", parent=normal, alignment=TA_LEFT),
        "pequeno": ParagraphStyle(
            "Pequeno", parent=normal, fontSize=8.5, leading=11, textColor=color_institucional("GRIS")
        ),
        "pequeno_centro": ParagraphStyle(
            "PequenoCentro", parent=normal, fontSize=7.5, leading=10,
            textColor=color_institucional("GRIS"), alignment=TA_CENTER
        ),
        "titulo": ParagraphStyle(
            "Titulo", parent=normal, fontName="Helvetica-Bold", fontSize=16, leading=20,
            alignment=TA_CENTER, textColor=color_institucional("AZUL"), spaceAfter=6,
        ),
        "subtitulo": ParagraphStyle(
            "Subtitulo", parent=normal, fontName="Helvetica-Bold", fontSize=11, leading=14,
            textColor=color_institucional("AZUL"), spaceBefore=8, spaceAfter=4,
        ),
        "celda": ParagraphStyle("Celda", parent=normal, fontSize=9, leading=11.5),
        "celda_titulo": ParagraphStyle(
            "CeldaTitulo", parent=normal, fontName="Helvetica-Bold", fontSize=9, leading=11.5,
            textColor=color_pdf("#FFFFFF"),
        ),
    }  # fmt: skip


def tabla(filas: list[list], anchos: list[float], estilos_parrafo: dict[str, ParagraphStyle]) -> Table:
    """Tabla con encabezado azul y filas alternadas; las celdas de texto se envuelven en Paragraph."""
    return tabla_con_texto(
        filas,
        anchos=anchos,
        estilo_cuerpo=estilos_parrafo["celda"],
        estilo_encabezado=estilos_parrafo["celda_titulo"],
        filas_encabezado=1,
        dividir_filas=True,
        reglas=[
            ("BACKGROUND", (0, 0), (-1, 0), color_institucional("AZUL")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [color_pdf("#FFFFFF"), color_institucional("AZUL_CLARO")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBDDE5")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ],
    )


def bloque_firma(
    estilos_parrafo: dict[str, ParagraphStyle], firma: FirmaDocumento | None = None
) -> list[Flowable]:
    """
    Línea de firma (centrada). Sin firma: espacio en blanco y el cargo del Director.
    Con firma (rúbrica dibujada en el celular): la rúbrica sobre la línea, el nombre y cargo del
    firmante autorizado, la fecha y hora y el código de verificación de la firma.
    KeepTogether evita que la rúbrica quede en una página y el nombre en la siguiente.
    """
    return [
        representar_rubrica(
            firma,
            nombre=FIRMANTE_NOMBRE,
            cargo=FIRMANTE_CARGO,
            estilo_nombre=estilos_parrafo["centro"],
            estilo_cargo=estilos_parrafo["centro"],
            dimensiones_rubrica=(6 * cm, 2.2 * cm),
            linea="_______________________________________",
            formatear_detalle=lambda rubrica: (
                f"Firmado electrónicamente el {rubrica.firmado_en:%d/%m/%Y %H:%M} · "
                f"Código {rubrica.codigo_verificacion}"
            ),
            estilo_detalle=estilos_parrafo["pequeno_centro"],
            nombre_negrita=True,
            espacio_sin_firma=1.3 * cm,
            espacio_con_firma=0.2 * cm,
        )
    ]


def membrete_y_pie(
    datos: DatosDocumento, titulo: str, marco: bool
) -> Callable[[Canvas, SimpleDocTemplate], None]:
    """Conserva la decoración clásica para quienes la seleccionen expresamente."""
    return crear_franja(
        alto_franja=2.1 * cm,
        color_franja="#0B5D7A",
        margen=2 * cm,
        cabecera=(
            (INSTITUCION, 1.05 * cm, "Helvetica-Bold", 12, "#FFFFFF"),
            (f"{ESCUELA} · {LEMA}", 1.55 * cm, "Helvetica", 9.5, "#FFFFFF"),
        ),
        derecha=(titulo.upper(), 1.3 * cm),
        pie_izquierdo=(
            f"{SISTEMA} · Documento No. {datos.numero} · Generado por {datos.expedido_por} "
            f"el {fecha_corta(datos.fecha_expedicion)}"
        ),
        pie_derecho=lambda pagina: f"Página {pagina}",
        base_pie=1.2 * cm,
        estilo_pie=("Helvetica", 7.5, "#4B6577"),
        marcos=((0.8 * cm, 3, "#B08D2E"), (1.05 * cm, 0.8, "#B08D2E")) if marco else (),
    )


def construir_pdf(
    datos: DatosDocumento,
    titulo: str,
    contenido: list[Flowable],
    *,
    pagina=CARTA,
    margen_superior: float = 3.0 * cm,
    marco: bool = False,
) -> bytes:
    """Arma el PDF con membrete y pie en cada página y devuelve sus bytes."""
    pagina_pdf = ConfiguracionPagina(formato=pagina, margen_superior=margen_superior)
    return _renderizar_documento(datos, titulo, contenido, pagina_pdf, membrete_y_pie(datos, titulo, marco))


def _renderizar_documento(datos, titulo, contenido, pagina, decorar):
    return renderizar_pdf(
        contenido,
        pagina,
        titulo=f"{titulo} — {datos.grado_y_nombre}",
        autor=ESCUELA,
        asunto=titulo,
        creador=SISTEMA,
        decorar=decorar,
    )
