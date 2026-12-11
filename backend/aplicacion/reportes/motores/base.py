"""Interfaz mínima de un motor documental."""

from typing import Protocol, TypeVar

Contenido = TypeVar("Contenido", contravariant=True)
Configuracion = TypeVar("Configuracion", contravariant=True)


class MotorDocumento(Protocol[Contenido, Configuracion]):
    """Entrega bytes. Cada formato elige su composición y sus opciones de salida."""

    def renderizar(self, contenido: Contenido, configuracion: Configuracion, /) -> bytes:
        """Construye el documento con las reglas del motor."""
