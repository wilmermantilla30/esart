"""Imágenes, tablas y figuras posicionadas en ReportLab."""

from io import BytesIO
from math import isfinite

from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Image, KeepTogether, Paragraph, Table, TableStyle

from aplicacion.reportes.motores.pdf.texto import color_pdf
from aplicacion.reportes.nucleo.imagenes import validar_imagen
from aplicacion.reportes.nucleo.tablas import EstiloCeldas
from aplicacion.reportes.nucleo.texto import escapar


def imagen(
    datos: bytes, *, ancho, alto, alineacion="CENTER", validar=True, mantener_proporcion=True
) -> Image:
    """Inserta una imagen PNG o JPEG en memoria dentro de un recuadro proporcional."""
    validar_imagen(datos, ancho=ancho, alto=alto, decodificar=validar)
    resultado = Image(
        BytesIO(datos), width=ancho, height=alto, kind="proportional" if mantener_proporcion else "direct"
    )
    resultado.hAlign = alineacion
    return resultado


def agrupar_firma(elementos):
    """Mantiene juntos los elementos que el generador eligió para su firma en flujo."""
    return KeepTogether(list(elementos))


def tabla_personalizada(
    filas, *, anchos, alturas=None, reglas=(), filas_encabezado=0, dividir_filas=False, estilos_celdas=()
) -> Table:
    """Construye una tabla divisible. Las reglas de ReportLab permiten bordes, fondos y SPAN."""
    resultado = Table(
        filas,
        colWidths=anchos,
        rowHeights=alturas,
        repeatRows=filas_encabezado,
        splitInRow=int(dividir_filas),
    )
    comandos = [
        regla for inicio, fin, estilo in estilos_celdas for regla in _reglas_celdas(inicio, fin, estilo)
    ]
    if comandos or reglas:
        resultado.setStyle(TableStyle([*comandos, *reglas]))
    return resultado


def _reglas_celdas(inicio, fin, estilo: EstiloCeldas):
    horizontal = {"izquierda": "LEFT", "centro": "CENTER", "derecha": "RIGHT"}
    vertical = {"arriba": "TOP", "medio": "MIDDLE", "abajo": "BOTTOM"}
    if estilo.alineacion is not None and estilo.alineacion not in horizontal:
        raise ValueError("Alineación horizontal de celda no admitida.")
    if estilo.alineacion_vertical is not None and estilo.alineacion_vertical not in vertical:
        raise ValueError("Alineación vertical de celda no admitida.")
    for comando, valor in (
        ("FONTNAME", estilo.fuente),
        ("FONTSIZE", estilo.tamano),
        ("TEXTCOLOR", color_pdf(estilo.color) if estilo.color is not None else None),
        ("BACKGROUND", color_pdf(estilo.fondo) if estilo.fondo is not None else None),
        (
            "ROWBACKGROUNDS",
            [color_pdf(c) for c in estilo.fondos_alternos] if estilo.fondos_alternos else None,
        ),
        ("ALIGN", horizontal.get(estilo.alineacion)),
        ("VALIGN", vertical.get(estilo.alineacion_vertical)),
        ("LEFTPADDING", estilo.relleno),
        ("RIGHTPADDING", estilo.relleno),
        ("TOPPADDING", estilo.relleno if estilo.relleno_superior is None else estilo.relleno_superior),
        ("BOTTOMPADDING", estilo.relleno if estilo.relleno_inferior is None else estilo.relleno_inferior),
    ):
        if valor is not None:
            yield comando, inicio, fin, valor
    if estilo.borde is not None:
        yield "GRID", inicio, fin, estilo.grosor_borde, color_pdf(estilo.borde)


def tabla_con_texto(filas, *, estilo_cuerpo, estilo_encabezado, filas_encabezado=1, **opciones):
    """Convierte las celdas simples en párrafos con los estilos elegidos."""
    contenido = [
        [celda if isinstance(celda, Flowable) else Paragraph(escapar(str(celda)), estilo) for celda in fila]
        for indice, fila in enumerate(filas)
        for estilo in (estilo_encabezado if indice < filas_encabezado else estilo_cuerpo,)
    ]
    return tabla_personalizada(contenido, filas_encabezado=filas_encabezado, **opciones)


class LienzoDocumento:
    """Herramientas de dibujo para encabezados, fondos y elementos posicionados."""

    def __init__(self, lienzo: Canvas):
        self.lienzo = lienzo

    def _figura(self, dibujar, coordenadas, *, borde, fondo):
        self.lienzo.saveState()
        try:
            if borde is not None:
                self.lienzo.setStrokeColor(color_pdf(borde))
            if fondo is not None:
                self.lienzo.setFillColor(color_pdf(fondo))
            dibujar(*coordenadas, stroke=int(borde is not None), fill=int(fondo is not None))
        finally:
            self.lienzo.restoreState()

    def rectangulo(self, x, y, ancho, alto, *, borde="#000000", fondo=None):
        self._figura(self.lienzo.rect, (x, y, ancho, alto), borde=borde, fondo=fondo)

    def circulo(self, x, y, radio, *, borde="#000000", fondo=None):
        self._figura(self.lienzo.circle, (x, y, radio), borde=borde, fondo=fondo)

    def linea(self, x1, y1, x2, y2, *, color="#000000", grosor=1):
        self.lienzo.saveState()
        try:
            self.lienzo.setStrokeColor(color_pdf(color))
            self.lienzo.setLineWidth(grosor)
            self.lienzo.line(x1, y1, x2, y2)
        finally:
            self.lienzo.restoreState()

    def colocar(self, elemento: Flowable, *, x, y, ancho, alto, rotacion=0):
        """Coloca un párrafo o imagen desde el borde inferior, rechazando el desbordamiento."""
        if not all(isfinite(valor) and valor > 0 for valor in (ancho, alto)):
            raise ValueError("El área asignada debe tener ancho y alto positivos y finitos.")
        self.lienzo.saveState()
        try:
            ancho_real, alto_real = elemento.wrapOn(self.lienzo, ancho, alto)
            if ancho_real > ancho or alto_real > alto:
                raise ValueError("El elemento no cabe en el área asignada.")
            self.lienzo.translate(x, y)
            if rotacion:
                self.lienzo.rotate(rotacion)
            elemento.drawOn(self.lienzo, 0, 0, _sW=ancho - ancho_real)
        finally:
            self.lienzo.restoreState()
