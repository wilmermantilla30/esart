"""Modelo y conversiones RGB independientes del formato de salida."""

import re
from dataclasses import dataclass, replace
from numbers import Real

_HEX = re.compile(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?")


@dataclass(frozen=True)
class ColorRGB:
    """Canales de color y opacidad normalizados entre cero y uno."""

    rojo: float
    verde: float
    azul: float
    opacidad: float = 1.0

    def __post_init__(self):
        for nombre in ("rojo", "verde", "azul", "opacidad"):
            canal = getattr(self, nombre)
            if isinstance(canal, bool) or not isinstance(canal, Real) or not 0 <= canal <= 1:
                raise ValueError(f"El canal {nombre} debe ser un número entre 0 y 1.")

    @classmethod
    def desde_hex(cls, codigo: str) -> "ColorRGB":
        """Lee #RRGGBB o #RRGGBBAA, con el alfa como último byte."""
        if not isinstance(codigo, str) or not _HEX.fullmatch(codigo):
            raise ValueError("El color HEX debe tener el formato #RRGGBB o #RRGGBBAA.")
        canales = [int(codigo[i : i + 2], 16) for i in range(1, len(codigo), 2)]
        return cls.desde_rgb(*canales)

    @classmethod
    def desde_rgb(cls, rojo: int, verde: int, azul: int, alfa: int = 255) -> "ColorRGB":
        """Lee canales RGB o RGBA enteros de 0 a 255."""
        canales = (rojo, verde, azul, alfa)
        for nombre, canal in zip(("rojo", "verde", "azul", "alfa"), canales, strict=True):
            if isinstance(canal, bool) or not isinstance(canal, int) or not 0 <= canal <= 255:
                raise ValueError(f"El canal {nombre} debe ser un entero entre 0 y 255.")
        return cls(*(canal / 255 for canal in canales))

    def a_rgb(self) -> tuple[int, int, int]:
        """Devuelve RGB de 8 bits, redondeado al byte más próximo."""
        return self.a_rgba()[:3]

    def a_rgba(self) -> tuple[int, int, int, int]:
        """Devuelve RGBA de 8 bits, con el alfa al final."""
        return tuple(int(canal * 255 + 0.5) for canal in (self.rojo, self.verde, self.azul, self.opacidad))

    def a_hex(self, *, incluir_alfa: bool = False) -> str:
        canales = self.a_rgba() if incluir_alfa else self.a_rgb()
        return "#" + "".join(f"{canal:02X}" for canal in canales)


def normalizar_color(valor, *, opacidad: float | None = None) -> ColorRGB:
    """Acepta HEX, ColorRGB o una tupla RGB/RGBA normalizada o de bytes."""
    if isinstance(valor, ColorRGB):
        color = valor
    elif isinstance(valor, str):
        color = ColorRGB.desde_hex(valor)
    elif isinstance(valor, tuple) and len(valor) in (3, 4):
        # Las tuplas 0 a 1, incluidos los enteros, conservan su interpretación histórica.
        if all(type(canal) is int for canal in valor) and any(canal > 1 for canal in valor):
            color = ColorRGB.desde_rgb(*valor)
        else:
            color = ColorRGB(*valor)
    else:
        raise ValueError("Indique un color HEX, ColorRGB o una tupla RGB/RGBA de 3 o 4 canales.")
    return color if opacidad is None else replace(color, opacidad=opacidad)


def __getattr__(nombre):
    """Compatibilidad temporal para importaciones de la antigua paleta."""
    if nombre == "COLORES_INSTITUCIONALES":
        from aplicacion.reportes.paletas import COLORES_INSTITUCIONALES

        return COLORES_INSTITUCIONALES
    raise AttributeError(nombre)
