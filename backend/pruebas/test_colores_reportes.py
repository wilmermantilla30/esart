"""Conversiones de color portables y su adaptación al motor PDF."""

from dataclasses import FrozenInstanceError

import pytest
from reportlab.lib.colors import HexColor

from aplicacion.reportes.maestro import (
    ColorRGB,
    SeccionPDF,
    color_institucional,
    color_pdf,
    crear_pagina,
    normalizar_color,
    renderizar_paginas,
)
from aplicacion.reportes.paletas import COLORES_INSTITUCIONALES


def test_conversion_hex_rgb_y_rgba():
    color = ColorRGB.desde_hex("#17365d80")
    assert color == ColorRGB.desde_rgb(23, 54, 93, 128)
    assert color.a_rgb() == (23, 54, 93)
    assert color.a_rgba() == (23, 54, 93, 128)
    assert color.a_hex() == "#17365D"
    assert color.a_hex(incluir_alfa=True) == "#17365D80"
    assert ColorRGB(0.1, 0.5, 0.2).a_rgb() == (26, 128, 51)
    with pytest.raises(FrozenInstanceError):
        color.opacidad = 1


def test_normalizar_colores_y_sobrescribir_opacidad():
    assert normalizar_color((1, 0, 0)) == ColorRGB(1, 0, 0)
    assert ColorRGB.desde_rgb(1, 0, 0).a_hex() == "#010000"
    assert normalizar_color((255, 255, 255)) == ColorRGB(1, 1, 1)
    assert normalizar_color((255, 0, 0, 128)).opacidad == 128 / 255
    assert normalizar_color((1, 0, 0, 0.5)).opacidad == 0.5
    assert normalizar_color("#FFFFFF00", opacidad=0.25) == ColorRGB(1, 1, 1, 0.25)


@pytest.mark.parametrize("codigo", ["#FFF", "#FFFFFG", "#FFFFFFFFFF", "FFFFFF", None])
def test_hex_invalido(codigo):
    with pytest.raises(ValueError, match="#RRGGBB"):
        ColorRGB.desde_hex(codigo)


@pytest.mark.parametrize("canal", [-1, 256, 2.5, True, None])
def test_rgb_invalido(canal):
    with pytest.raises(ValueError, match="alfa.*0 y 255"):
        ColorRGB.desde_rgb(255, 255, 255, canal)


@pytest.mark.parametrize("canal", [-0.1, 1.01, float("nan"), float("inf"), "1", True])
def test_normalizado_invalido(canal):
    with pytest.raises(ValueError, match="opacidad.*0 y 1"):
        normalizar_color("#FFFFFF", opacidad=canal)


def test_paleta_compatible_y_colores_pdf_libres():
    from aplicacion.reportes.nucleo import colores

    assert colores.COLORES_INSTITUCIONALES is COLORES_INSTITUCIONALES
    for nombre, hex_color in COLORES_INSTITUCIONALES.items():
        assert color_institucional(nombre) == HexColor(hex_color)
    assert color_pdf(HexColor("#17365D")) == HexColor("#17365D")

    def dibujar(lienzo, _numero):
        lienzo.agregar_rectangulo(
            x=2,
            y=4,
            ancho=100,
            alto=30,
            color_fondo="#E6F4FA80",
            color_borde=(0, 0, 0),
        )
        lienzo.agregar_texto(
            "APTO",
            x=4,
            y=6,
            ancho=90,
            alto=24,
            color=ColorRGB(0.1, 0.5, 0.2, 0.25),
        )

    pdf = renderizar_paginas([SeccionPDF(crear_pagina(ancho=200, alto=160), libre=dibujar)])
    assert pdf.startswith(b"%PDF-")
    assert b"/ca .501961" in pdf and b"/ca .25" in pdf
