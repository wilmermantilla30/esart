"""Unidades de medida y dimensiones físicas independientes del motor."""

from types import MappingProxyType

PULGADA = 72.0
CENTIMETRO = PULGADA / 2.54
MILIMETRO = CENTIMETRO * 0.1
UNIDADES = MappingProxyType({"pt": 1.0, "mm": MILIMETRO, "cm": CENTIMETRO, "in": PULGADA})


def a_puntos(valor: float, unidad: str) -> float:
    """Convierte una longitud a puntos tipográficos."""
    return valor * UNIDADES[unidad]
