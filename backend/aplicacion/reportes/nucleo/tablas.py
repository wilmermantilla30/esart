"""Opciones de celdas independientes del motor de salida."""

from dataclasses import dataclass

from aplicacion.reportes.nucleo.colores import ColorRGB

Color = str | ColorRGB | tuple[float, float, float] | tuple[float, float, float, float]


@dataclass(frozen=True)
class EstiloCeldas:
    """Propiedades opcionales para un rango de celdas."""

    fuente: str | None = None
    tamano: float | None = None
    color: Color | None = None
    fondo: Color | None = None
    fondos_alternos: tuple[Color, ...] = ()
    borde: Color | None = None
    grosor_borde: float = 1
    alineacion: str | None = None
    alineacion_vertical: str | None = None
    relleno: float | None = None
    relleno_superior: float | None = None
    relleno_inferior: float | None = None
