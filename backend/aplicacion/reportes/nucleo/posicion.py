"""Regiones con origen superior izquierdo, expresadas internamente en puntos."""

from dataclasses import dataclass
from math import isfinite

from aplicacion.reportes.nucleo.geometria import a_puntos


@dataclass(frozen=True)
class Region:
    x: float
    y: float
    ancho: float
    alto: float

    def __post_init__(self):
        if not all(isfinite(v) for v in (self.x, self.y, self.ancho, self.alto)):
            raise ValueError("La región requiere coordenadas finitas.")
        if min(self.x, self.y) < 0 or min(self.ancho, self.alto) <= 0:
            raise ValueError("La región requiere coordenadas no negativas y dimensiones positivas.")

    def interior(self, x, y, ancho, alto, *, unidad="pt"):
        """Abre una región relativa, comprobando sus límites."""
        x, y, ancho, alto = (a_puntos(v, unidad) for v in (x, y, ancho, alto))
        if x < 0 or y < 0 or x + ancho > self.ancho + 1e-8 or y + alto > self.alto + 1e-8:
            raise ValueError("El elemento está fuera de su región.")
        return Region(self.x + x, self.y + y, ancho, alto)

    def distribuir(self, *, columnas=1, filas=1, separacion=0, unidad="pt"):
        """Divide la región en celdas iguales, ordenadas de arriba abajo y de izquierda a derecha."""
        separacion = a_puntos(separacion, unidad)
        if columnas < 1 or filas < 1 or not isfinite(separacion) or separacion < 0:
            raise ValueError("Distribución de región no válida.")
        ancho = (self.ancho - (columnas - 1) * separacion) / columnas
        alto = (self.alto - (filas - 1) * separacion) / filas
        return tuple(
            self.interior(columna * (ancho + separacion), fila * (alto + separacion), ancho, alto)
            for fila in range(filas)
            for columna in range(columnas)
        )
