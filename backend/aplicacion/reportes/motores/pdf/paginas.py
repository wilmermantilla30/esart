"""Secciones PDF con flujo automático y zonas de composición libre."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from io import BytesIO

from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Spacer,
)

from aplicacion.reportes.motores.pdf.motor_pdf import _construir
from aplicacion.reportes.motores.pdf.posicion import LienzoPagina
from aplicacion.reportes.nucleo.pagina import ConfiguracionPagina
from aplicacion.reportes.nucleo.posicion import Region

Decorador = Callable[[LienzoPagina, int], None]


@dataclass(frozen=True)
class SeccionPDF:
    """Páginas de un mismo tamaño con flujo o con una composición libre."""

    pagina: ConfiguracionPagina
    contenido: tuple[Flowable, ...] = ()
    libre: Decorador | None = None
    fondo: Decorador | None = None
    encabezado: Decorador | None = None
    pie: Decorador | None = None
    lateral_izquierdo: Decorador | None = None
    lateral_derecho: Decorador | None = None

    def __post_init__(self):
        object.__setattr__(self, "contenido", tuple(self.contenido))
        if self.libre is not None and self.contenido:
            raise ValueError("Para combinar flujo y coordenadas, use las zonas reservadas de la sección.")
        for decorador, margen in zip(
            (self.lateral_izquierdo, self.lateral_derecho, self.encabezado, self.pie),
            self.pagina.margenes,
            strict=True,
        ):
            if decorador is not None and margen <= 0:
                raise ValueError("Una zona reservada requiere un margen positivo.")

    def plantilla(self, identificador: str) -> PageTemplate:
        ancho, alto = self.pagina.dimensiones
        izquierda, derecha, arriba, abajo = self.pagina.margenes
        util_ancho, util_alto = self.pagina.area_util
        marco = Frame(
            izquierda,
            abajo,
            util_ancho,
            util_alto,
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
        )

        def decorar(canvas, documento):
            pagina = LienzoPagina(canvas, alto, Region(0, 0, ancho, alto))
            if self.pagina.color_fondo is not None:
                pagina.agregar_rectangulo(
                    x=0, y=0, ancho=ancho, alto=alto, color_fondo=self.pagina.color_fondo
                )
            if self.fondo is not None:
                self.fondo(pagina, documento.page)
            if self.libre is not None:
                self.libre(
                    pagina.subregion(x=izquierda, y=arriba, ancho=util_ancho, alto=util_alto), documento.page
                )
            for dibujar, x, y, w, h in (
                (self.encabezado, 0, 0, ancho, arriba),
                (self.pie, 0, alto - abajo, ancho, abajo),
                (self.lateral_izquierdo, 0, arriba, izquierda, util_alto),
                (self.lateral_derecho, ancho - derecha, arriba, derecha, util_alto),
            ):
                if dibujar is not None:
                    dibujar(pagina.subregion(x=x, y=y, ancho=w, alto=h), documento.page)

        return PageTemplate(id=identificador, frames=[marco], onPage=decorar, pagesize=(ancho, alto))


def renderizar_paginas(
    secciones: Iterable[SeccionPDF], *, titulo="", autor="", asunto="", creador=""
) -> bytes:
    """Genera un PDF con tamaños y composición independientes por sección."""
    secciones = tuple(secciones)
    salida = BytesIO()
    documento = BaseDocTemplate(salida, title=titulo, author=autor, subject=asunto, creator=creador)
    contenido = []
    for indice, seccion in enumerate(secciones):
        identificador = f"seccion-{indice}"
        documento.addPageTemplates(seccion.plantilla(identificador))
        if indice:
            contenido.extend((NextPageTemplate(identificador), PageBreak()))
        contenido.extend(seccion.contenido or (Spacer(0, 0),))
    _construir(documento, contenido)
    return salida.getvalue()
