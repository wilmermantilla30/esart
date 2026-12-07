"""Adaptación de texto, tipografía y color a ReportLab."""

from types import MappingProxyType

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import getRegisteredFontNames, standardFonts
from reportlab.platypus import ListFlowable, ListItem, Paragraph

from aplicacion.reportes.nucleo.colores import ColorRGB, normalizar_color
from aplicacion.reportes.nucleo.texto import ConfiguracionTexto, escapar

_ALINEACIONES = MappingProxyType(
    {"izquierda": TA_LEFT, "centro": TA_CENTER, "derecha": TA_RIGHT, "justificado": TA_JUSTIFY}
)


def color_pdf(valor, *, opacidad=None) -> colors.Color:
    """Convierte un color del núcleo o de ReportLab en un color PDF independiente."""
    if isinstance(valor, colors.Color):
        valor = ColorRGB(valor.red, valor.green, valor.blue, valor.alpha)
    rgb = normalizar_color(valor, opacidad=opacidad)
    return colors.Color(rgb.rojo, rgb.verde, rgb.azul, alpha=rgb.opacidad)


def estilo_texto(
    *,
    fuente="Helvetica",
    tamano=10.5,
    alineacion="izquierda",
    interlineado=None,
    espacio_antes=0,
    espacio_despues=0,
    color="#000000",
) -> ParagraphStyle:
    """Crea un estilo local con una fuente PDF estándar y ajuste automático de líneas."""
    if (
        fuente not in standardFonts and fuente not in getRegisteredFontNames()
    ) or alineacion not in _ALINEACIONES:
        raise ValueError("Fuente o alineación no soportada.")
    configuracion = ConfiguracionTexto(
        fuente, tamano, alineacion, interlineado, espacio_antes, espacio_despues
    )
    return ParagraphStyle(
        "Texto",
        fontName=fuente,
        fontSize=tamano,
        alignment=_ALINEACIONES[alineacion],
        leading=configuracion.altura_linea,
        spaceBefore=espacio_antes,
        spaceAfter=espacio_despues,
        textColor=color_pdf(color),
    )


def texto(contenido: str, estilo: ParagraphStyle, *, negrita=False, cursiva=False, subrayado=False):
    """Convierte texto plano multilínea en un párrafo, escapando los datos antes del marcado."""
    contenido = escapar(contenido).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br/>")
    for activo, etiqueta in ((negrita, "b"), (cursiva, "i"), (subrayado, "u")):
        if activo:
            contenido = f"<{etiqueta}>{contenido}</{etiqueta}>"
    return Paragraph(contenido, estilo)


def lista(vinetas, estilo, *, numerada=False):
    """Construye una lista que admite saltos de página y protege los datos como texto plano."""
    items = [ListItem(Paragraph(escapar(valor), estilo)) for valor in vinetas]
    if numerada:
        return ListFlowable(items, bulletType="1", bulletFormat="%s.", leftIndent=14)
    return ListFlowable(items, bulletType="bullet", leftIndent=14)
