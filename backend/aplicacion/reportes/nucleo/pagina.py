"""Configuración de dimensiones, márgenes y área disponible."""

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType

from aplicacion.reportes.nucleo.geometria import CENTIMETRO as cm
from aplicacion.reportes.nucleo.geometria import MILIMETRO, PULGADA, UNIDADES, a_puntos

CARTA = (8.5 * PULGADA, 11 * PULGADA)
_FORMATOS = MappingProxyType(
    {"CARTA": CARTA, "OFICIO": (8.5 * PULGADA, 14 * PULGADA), "A4": (210 * MILIMETRO, 297 * MILIMETRO)}
)


@dataclass(frozen=True)
class ConfiguracionPagina:
    """Formato y márgenes independientes. Las dimensiones personalizadas usan la unidad indicada."""

    formato: str | tuple[float, float] = "CARTA"
    orientacion: str | None = None
    margen_superior: float | None = None
    margen_inferior: float | None = None
    margen_izquierdo: float | None = None
    margen_derecho: float | None = None
    unidad: str = "pt"
    color_fondo: str | tuple[float, float, float] | None = None

    def __post_init__(self):
        if not isinstance(self.formato, str):
            object.__setattr__(self, "formato", tuple(self.formato))
        if self.unidad not in UNIDADES or self.orientacion not in (None, "vertical", "horizontal"):
            raise ValueError("Unidad u orientación de página no soportada.")
        ancho, alto = self.dimensiones
        izquierda, derecha, arriba, abajo = self.margenes
        if any(not isfinite(valor) or valor <= 0 for valor in (ancho, alto)):
            raise ValueError("Las dimensiones de página deben ser finitas y positivas.")
        if any(not isfinite(valor) or valor < 0 for valor in self.margenes):
            raise ValueError("Los márgenes deben ser finitos y no negativos.")
        if izquierda + derecha >= ancho or arriba + abajo >= alto:
            raise ValueError("Los márgenes deben dejar un área útil positiva.")

    @property
    def dimensiones(self) -> tuple[float, float]:
        if isinstance(self.formato, str):
            if self.formato.upper() not in _FORMATOS:
                raise ValueError(f"Formato de página no soportado: {self.formato}.")
            dimensiones = _FORMATOS[self.formato.upper()]
        else:
            dimensiones = tuple(a_puntos(valor, self.unidad) for valor in self.formato)
            if len(dimensiones) != 2:
                raise ValueError("El formato personalizado requiere ancho y alto.")
        if self.orientacion == "vertical":
            return min(dimensiones), max(dimensiones)
        if self.orientacion == "horizontal":
            return max(dimensiones), min(dimensiones)
        return dimensiones

    @property
    def margenes(self) -> tuple[float, float, float, float]:
        configurados = (
            self.margen_izquierdo,
            self.margen_derecho,
            self.margen_superior,
            self.margen_inferior,
        )
        predeterminados = (2.2 * cm, 2.2 * cm, 3.0 * cm, 2.0 * cm)
        return tuple(
            defecto if valor is None else a_puntos(valor, self.unidad)
            for valor, defecto in zip(configurados, predeterminados, strict=True)
        )

    @property
    def area_util(self) -> tuple[float, float]:
        ancho, alto = self.dimensiones
        izquierda, derecha, arriba, abajo = self.margenes
        return ancho - izquierda - derecha, alto - arriba - abajo


def crear_pagina(
    *,
    formato=None,
    ancho=None,
    alto=None,
    unidad="pt",
    orientacion=None,
    margen_superior=0,
    margen_inferior=0,
    margen_izquierdo=0,
    margen_derecho=0,
    color_fondo=None,
) -> ConfiguracionPagina:
    """Página nueva con formato explícito y sin márgenes ni fondo si se omiten."""
    if formato is None and ancho is not None and alto is not None:
        formato = (ancho, alto)
    elif formato is None or ancho is not None or alto is not None:
        raise ValueError("Indique un formato o un par de dimensiones.")
    return ConfiguracionPagina(
        formato=formato,
        unidad=unidad,
        orientacion=orientacion,
        margen_superior=margen_superior,
        margen_inferior=margen_inferior,
        margen_izquierdo=margen_izquierdo,
        margen_derecho=margen_derecho,
        color_fondo=color_fondo,
    )
