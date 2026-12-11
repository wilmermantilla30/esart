"""Composición PDF con coordenadas desde la esquina superior izquierda."""

from math import cos, isfinite, radians, sin
from pathlib import Path

from reportlab.platypus import Paragraph

from aplicacion.reportes.motores.pdf.recursos import LienzoDocumento, imagen, tabla_personalizada
from aplicacion.reportes.motores.pdf.texto import color_pdf, estilo_texto, texto
from aplicacion.reportes.nucleo.geometria import a_puntos
from aplicacion.reportes.nucleo.posicion import Region

_HORIZONTAL = ("izquierda", "centro", "derecha")
_VERTICAL = ("arriba", "medio", "abajo")


def cargar_imagen_autorizada(archivo, *, raiz) -> bytes:
    """Lee una imagen relativa a un directorio de recursos confiable del generador."""
    try:
        if Path(archivo).is_absolute():
            raise ValueError
        base = Path(raiz).resolve(strict=True)
        destino = (base / archivo).resolve(strict=True)
        if not destino.is_relative_to(base) or not destino.is_file():
            raise ValueError
        return destino.read_bytes()
    except (OSError, ValueError):
        raise ValueError("Imagen inexistente o fuera del directorio de recursos autorizado.") from None


class LienzoPagina:
    """Dibuja dentro de una región y conserva el orden de superposición de las llamadas."""

    def __init__(self, lienzo, alto_pagina, region: Region):
        self._lienzo = lienzo
        self._alto_pagina = alto_pagina
        self.region = region

    def subregion(self, *, x, y, ancho, alto, unidad="pt", margen=0):
        """Devuelve un lienzo relativo con un margen interno opcional."""
        area = self.region.interior(x, y, ancho, alto, unidad=unidad)
        if margen:
            area = area.interior(margen, margen, ancho - 2 * margen, alto - 2 * margen, unidad=unidad)
        return LienzoPagina(self._lienzo, self._alto_pagina, area)

    def distribuir(self, *, columnas=1, filas=1, separacion=0, unidad="pt"):
        return tuple(
            LienzoPagina(self._lienzo, self._alto_pagina, area)
            for area in self.region.distribuir(
                columnas=columnas, filas=filas, separacion=separacion, unidad=unidad
            )
        )

    def colocar(
        self,
        elemento,
        *,
        x,
        y,
        ancho,
        alto,
        unidad="pt",
        horizontal="izquierda",
        vertical="arriba",
        rotacion=0,
        opacidad=1,
    ):
        """Posiciona un elemento y comprueba el recuadro, incluso después del giro."""
        if horizontal not in _HORIZONTAL or vertical not in _VERTICAL:
            raise ValueError("Alineación de la región no admitida.")
        if not isfinite(rotacion) or not 0 <= opacidad <= 1:
            raise ValueError("Rotación u opacidad no válida.")
        area = self.region.interior(x, y, ancho, alto, unidad=unidad)
        real_ancho, real_alto = elemento.wrapOn(self._lienzo, area.ancho, area.alto)
        angulo = radians(rotacion)
        coseno, seno = abs(cos(angulo)), abs(sin(angulo))
        if rotacion:
            limites = [area.ancho]
            if coseno > 1e-8:
                limites.append((area.ancho - seno * real_alto) / coseno)
            if seno > 1e-8:
                limites.append((area.alto - coseno * real_alto) / seno)
            ancho_disponible = min(limites)
            if 0 < ancho_disponible < real_ancho:
                real_ancho, real_alto = elemento.wrapOn(self._lienzo, ancho_disponible, area.alto)
        ancho_giro = coseno * real_ancho + seno * real_alto
        alto_giro = seno * real_ancho + coseno * real_alto
        if ancho_giro > area.ancho + 1e-8 or alto_giro > area.alto + 1e-8:
            raise ValueError("El elemento no cabe en el área asignada.")
        centro_x = area.x + (area.ancho - ancho_giro) * _HORIZONTAL.index(horizontal) / 2 + ancho_giro / 2
        centro_y = area.y + (area.alto - alto_giro) * _VERTICAL.index(vertical) / 2 + alto_giro / 2
        self._lienzo.saveState()
        try:
            if opacidad != 1:
                self._lienzo.setFillAlpha(opacidad)
            self._lienzo.translate(centro_x, self._alto_pagina - centro_y)
            if rotacion:
                self._lienzo.rotate(rotacion)
            elemento.drawOn(self._lienzo, -real_ancho / 2, -real_alto / 2)
        finally:
            self._lienzo.restoreState()

    def agregar_texto(
        self,
        contenido,
        *,
        x,
        y,
        ancho,
        alto,
        unidad="pt",
        fuente="Helvetica",
        tamano=10.5,
        color="#000000",
        alineacion="izquierda",
        alineacion_vertical="arriba",
        interlineado=None,
        espacio_antes=0,
        espacio_despues=0,
        negrita=False,
        cursiva=False,
        subrayado=False,
        rotacion=0,
        marcado=False,
    ):
        """Coloca texto plano o marcado interno de confianza."""
        estilo = estilo_texto(
            fuente=fuente,
            tamano=tamano,
            alineacion=alineacion,
            interlineado=interlineado,
            color=color,
        )
        parrafo = (
            Paragraph(contenido, estilo)
            if marcado
            else texto(contenido, estilo, negrita=negrita, cursiva=cursiva, subrayado=subrayado)
        )
        self.colocar(
            parrafo,
            x=x,
            y=y + espacio_antes,
            ancho=ancho,
            alto=alto - espacio_antes - espacio_despues,
            unidad=unidad,
            vertical=alineacion_vertical,
            rotacion=rotacion,
        )

    def agregar_imagen(
        self,
        *,
        x,
        y,
        ancho,
        alto,
        datos=None,
        archivo=None,
        raiz=None,
        unidad="pt",
        mantener_proporcion=True,
        opacidad=1,
        horizontal="centro",
        vertical="medio",
    ):
        """Coloca bytes o carga una ruta relativa al directorio autorizado."""
        if datos is None and archivo is not None and raiz is not None:
            datos = cargar_imagen_autorizada(archivo, raiz=raiz)
        elif datos is None or archivo is not None:
            raise ValueError("Indique bytes de imagen o una ruta relativa con su directorio autorizado.")
        elemento = imagen(
            datos,
            ancho=a_puntos(ancho, unidad),
            alto=a_puntos(alto, unidad),
            mantener_proporcion=mantener_proporcion,
        )
        self.colocar(
            elemento,
            x=x,
            y=y,
            ancho=ancho,
            alto=alto,
            unidad=unidad,
            horizontal=horizontal,
            vertical=vertical,
            opacidad=opacidad,
        )

    def agregar_tabla(self, filas, *, x, y, anchos, alto, alturas=None, reglas=(), unidad="pt"):
        """Coloca una tabla en un recuadro fijo. Usa tabla_personalizada para flujo multipágina."""
        anchos = tuple(anchos)
        tabla = tabla_personalizada(
            filas,
            anchos=[a_puntos(v, unidad) for v in anchos],
            alturas=None if alturas is None else [a_puntos(v, unidad) for v in alturas],
            reglas=reglas,
        )
        self.colocar(tabla, x=x, y=y, ancho=sum(anchos), alto=alto, unidad=unidad)

    def agregar_rectangulo(
        self,
        *,
        x,
        y,
        ancho,
        alto,
        unidad="pt",
        color_fondo=None,
        color_borde=None,
        grosor_borde=1,
        radio=0,
    ):
        area = self.region.interior(x, y, ancho, alto, unidad=unidad)
        radio = a_puntos(radio, unidad)
        if not 0 <= radio <= min(area.ancho, area.alto) / 2 or not isfinite(grosor_borde) or grosor_borde < 0:
            raise ValueError("Radio o grosor de borde no válido.")
        lienzo = self._lienzo
        lienzo.saveState()
        try:
            if color_fondo is not None:
                lienzo.setFillColor(color_pdf(color_fondo))
            if color_borde is not None:
                lienzo.setStrokeColor(color_pdf(color_borde))
                lienzo.setLineWidth(grosor_borde)
            geometria = (area.x, self._alto_pagina - area.y - area.alto, area.ancho, area.alto)
            opciones = {"stroke": int(color_borde is not None), "fill": int(color_fondo is not None)}
            if radio:
                lienzo.roundRect(*geometria, radio, **opciones)
            else:
                lienzo.rect(*geometria, **opciones)
        finally:
            lienzo.restoreState()

    def agregar_linea(self, *, x1, y1, x2, y2, unidad="pt", color="#000000", grosor=1):
        x1, y1, x2, y2 = (a_puntos(v, unidad) for v in (x1, y1, x2, y2))
        if not (
            0 <= x1 <= self.region.ancho
            and 0 <= x2 <= self.region.ancho
            and 0 <= y1 <= self.region.alto
            and 0 <= y2 <= self.region.alto
        ):
            raise ValueError("La línea está fuera de su región.")
        LienzoDocumento(self._lienzo).linea(
            self.region.x + x1,
            self._alto_pagina - self.region.y - y1,
            self.region.x + x2,
            self._alto_pagina - self.region.y - y2,
            color=color,
            grosor=grosor,
        )

    def agregar_circulo(self, *, x, y, radio, unidad="pt", color_fondo=None, color_borde="#000000"):
        area = self.region.interior(x - radio, y - radio, 2 * radio, 2 * radio, unidad=unidad)
        radio = area.ancho / 2
        LienzoDocumento(self._lienzo).circulo(
            area.x + radio,
            self._alto_pagina - area.y - radio,
            radio,
            borde=color_borde,
            fondo=color_fondo,
        )
