"""Motor PDF. Adapta una configuración de página y elementos de ReportLab a bytes."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from io import BytesIO

from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, LayoutError, SimpleDocTemplate

from aplicacion.reportes.motores.base import MotorDocumento
from aplicacion.reportes.motores.pdf.posicion import LienzoPagina
from aplicacion.reportes.nucleo.contratos import ErrorGeneracionDocumento
from aplicacion.reportes.nucleo.pagina import ConfiguracionPagina
from aplicacion.reportes.nucleo.posicion import Region


def _construir(documento, elementos, **opciones):
    if not elementos:
        raise ErrorGeneracionDocumento("El documento no contiene elementos para generar un PDF.")
    try:
        documento.build(elementos, **opciones)
    except (LayoutError, OSError):
        raise ErrorGeneracionDocumento("No fue posible componer el documento PDF.") from None


@dataclass(frozen=True)
class OpcionesPDF:
    """Página, metadatos y decoración propios de la salida PDF."""

    pagina: ConfiguracionPagina
    titulo: str = ""
    autor: str = ""
    asunto: str = ""
    creador: str = ""
    decorar: Callable[[Canvas, SimpleDocTemplate], None] | None = None


class MotorPDF(MotorDocumento[Iterable[Flowable], OpcionesPDF]):
    """Renderiza PDF en memoria con una plantilla local a cada llamada."""

    def renderizar(self, contenido: Iterable[Flowable], configuracion: OpcionesPDF, /) -> bytes:
        pagina = configuracion.pagina
        decorar = configuracion.decorar
        salida = BytesIO()
        izquierda, derecha, arriba, abajo = pagina.margenes
        documento = SimpleDocTemplate(
            salida,
            pagesize=pagina.dimensiones,
            leftMargin=izquierda,
            rightMargin=derecha,
            topMargin=arriba,
            bottomMargin=abajo,
            title=configuracion.titulo,
            author=configuracion.autor,
            subject=configuracion.asunto,
            creator=configuracion.creador,
        )
        if pagina.color_fondo is not None:
            previo = decorar

            def decorar(canvas, plantilla):
                ancho, alto = pagina.dimensiones
                lienzo = LienzoPagina(canvas, alto, Region(0, 0, ancho, alto))
                lienzo.agregar_rectangulo(x=0, y=0, ancho=ancho, alto=alto, color_fondo=pagina.color_fondo)
                if previo is not None:
                    previo(canvas, plantilla)

        opciones = {} if decorar is None else {"onFirstPage": decorar, "onLaterPages": decorar}
        _construir(documento, list(contenido), **opciones)
        return salida.getvalue()


def renderizar_pdf(
    contenido,
    pagina: ConfiguracionPagina,
    *,
    titulo="",
    autor="",
    asunto="",
    creador="",
    decorar=None,
) -> bytes:
    """Renderiza una secuencia de Flowable en memoria, con un callback opcional por página."""
    opciones = OpcionesPDF(
        pagina=pagina, titulo=titulo, autor=autor, asunto=asunto, creador=creador, decorar=decorar
    )
    return MotorPDF().renderizar(contenido, opciones)
