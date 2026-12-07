"""Validación de imágenes en memoria para cualquier motor de salida."""

from io import BytesIO
from math import isfinite

from PIL import Image


def validar_imagen(datos: bytes, *, ancho: float, alto: float, decodificar: bool = True) -> None:
    """Valida los bytes y el recuadro. Una carga nueva debe decodificarse."""
    if not isinstance(datos, bytes) or not datos:
        raise ValueError("La imagen debe recibirse como bytes no vacíos.")
    if not all(isfinite(valor) and valor > 0 for valor in (ancho, alto)):
        raise ValueError("El ancho y alto de la imagen deben ser positivos y finitos.")
    if decodificar:
        try:
            with Image.open(BytesIO(datos), formats=("PNG", "JPEG")) as archivo:
                archivo.load()
        except (OSError, SyntaxError, Image.DecompressionBombError):
            raise ValueError("Imagen PNG o JPEG inválida.") from None
