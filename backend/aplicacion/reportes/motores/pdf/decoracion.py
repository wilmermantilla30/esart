"""Adaptadores para la decoración visual de páginas PDF."""

from aplicacion.reportes.motores.pdf.posicion import LienzoPagina
from aplicacion.reportes.motores.pdf.texto import color_pdf
from aplicacion.reportes.nucleo.posicion import Region


def crear_decoracion(dibujar):
    """Adapta una composición libre al callback de página del motor de flujo."""

    def decorar(canvas, documento):
        ancho, alto = documento.pagesize
        dibujar(LienzoPagina(canvas, alto, Region(0, 0, ancho, alto)), documento.page)

    return decorar


def crear_franja(
    *,
    alto_franja,
    color_franja,
    margen,
    cabecera,
    derecha,
    pie_izquierdo,
    pie_derecho,
    base_pie,
    estilo_pie,
    marcos=(),
):
    """Dibuja líneas de texto por su línea base y marcos definidos por el llamador."""

    def decorar(lienzo, documento):
        ancho, alto = documento.pagesize
        if marcos:
            lienzo.saveState()
            color_anterior = None
            for retiro, grosor, color in marcos:
                if color != color_anterior:
                    lienzo.setStrokeColor(color_pdf(color))
                    color_anterior = color
                lienzo.setLineWidth(grosor)
                lienzo.rect(retiro, retiro, ancho - 2 * retiro, alto - 2 * retiro)
            lienzo.restoreState()
        lienzo.saveState()
        try:
            lienzo.setFillColor(color_pdf(color_franja))
            lienzo.rect(0, alto - alto_franja, ancho, alto_franja, stroke=0, fill=1)
            color_anterior = color_franja
            for contenido, base, fuente, tamano, color in cabecera:
                if color != color_anterior:
                    lienzo.setFillColor(color_pdf(color))
                    color_anterior = color
                lienzo.setFont(fuente, tamano)
                lienzo.drawString(margen, alto - base, contenido)
            contenido, base = derecha
            lienzo.drawRightString(ancho - margen, alto - base, contenido)
            fuente, tamano, color = estilo_pie
            lienzo.setFillColor(color_pdf(color))
            lienzo.setFont(fuente, tamano)
            lienzo.drawString(margen, base_pie, pie_izquierdo)
            lienzo.drawRightString(ancho - margen, base_pie, pie_derecho(documento.page))
        finally:
            lienzo.restoreState()

    return decorar
