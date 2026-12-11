"""Configuración de texto y tipografía, con utilidades de formato."""

from dataclasses import dataclass
from datetime import date
from math import isfinite


@dataclass(frozen=True)
class ConfiguracionTexto:
    """Estilo independiente de las fuentes y alineaciones admitidas por cada motor."""

    fuente: str
    tamano: float
    alineacion: str
    interlineado: float | None = None
    espacio_antes: float = 0
    espacio_despues: float = 0

    def __post_init__(self):
        if (
            not isfinite(self.tamano)
            or self.tamano <= 0
            or (self.interlineado is not None and (not isfinite(self.interlineado) or self.interlineado <= 0))
        ):
            raise ValueError("El tamaño y el interlineado deben ser positivos y finitos.")

    @property
    def altura_linea(self) -> float:
        return self.tamano * 1.4 if self.interlineado is None else self.interlineado


MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)  # fmt: skip


def fecha_larga(valor: date | None) -> str:
    """18 de noviembre de 2026."""
    if valor is None:
        return "—"
    return f"{valor.day} de {MESES[valor.month - 1]} de {valor.year}"


def fecha_corta(valor: date | None) -> str:
    """18/11/2026."""
    return valor.strftime("%d/%m/%Y") if valor else "—"


def escapar(texto: str | None) -> str:
    """Escapa texto plano antes de interpolarlo en un lenguaje de marcado."""
    return (texto or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
