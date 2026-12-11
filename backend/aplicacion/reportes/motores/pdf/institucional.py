"""Importaciones históricas del perfil ESART y del generador base."""

from aplicacion.reportes.diseno_esart import (  # noqa: F401
    CIUDAD,
    ESCUELA,
    ESCUELA_TEXTO,
    FIRMANTE_CARGO,
    FIRMANTE_NOMBRE,
    INSTITUCION,
    LEMA,
    SISTEMA,
    bloque_firma,
    color_institucional,
    construir_pdf,
    estilos,
    tabla,
)
from aplicacion.reportes.motores.pdf.generador import GeneradorDocumentoBase as GeneradorDocumentoBase
