"""Fachada pública estable del motor documental ESART."""

# Las importaciones de esta fachada son reexportaciones públicas.
# ruff: noqa: F401

from importlib import import_module

from aplicacion.reportes.identidad_esart import (
    CIUDAD,
    ESCUELA,
    ESCUELA_TEXTO,
    FIRMANTE_CARGO,
    FIRMANTE_NOMBRE,
    INSTITUCION,
    LEMA,
    SISTEMA,
)
from aplicacion.reportes.motores.base import MotorDocumento
from aplicacion.reportes.motores.pdf.decoracion import crear_decoracion, crear_franja
from aplicacion.reportes.motores.pdf.firmas import representar_firma, representar_rubrica
from aplicacion.reportes.motores.pdf.generador import GeneradorDocumentoBase
from aplicacion.reportes.motores.pdf.motor_pdf import (
    MotorPDF,
    OpcionesPDF,
    renderizar_pdf,
)
from aplicacion.reportes.motores.pdf.paginas import SeccionPDF, renderizar_paginas
from aplicacion.reportes.motores.pdf.posicion import LienzoPagina, cargar_imagen_autorizada
from aplicacion.reportes.motores.pdf.recursos import (
    LienzoDocumento,
    agrupar_firma,
    imagen,
    tabla_con_texto,
    tabla_personalizada,
)
from aplicacion.reportes.motores.pdf.texto import (
    ParagraphStyle,
    color_pdf,
    estilo_texto,
    lista,
    texto,
)
from aplicacion.reportes.nucleo.colores import ColorRGB, normalizar_color
from aplicacion.reportes.nucleo.contratos import (
    CriterioDocumento,
    CursoDocumento,
    DatosDocumento,
    DocumentoNoDisponible,
    ErrorGeneracionDocumento,
    FirmaDocumento,
    HistorialCursoDocumento,
    MateriaDocumento,
    ReentrenamientoDocumento,
    datos_a_json,
    datos_desde_json,
)
from aplicacion.reportes.nucleo.geometria import CENTIMETRO as cm
from aplicacion.reportes.nucleo.pagina import ConfiguracionPagina, crear_pagina
from aplicacion.reportes.nucleo.posicion import Region
from aplicacion.reportes.nucleo.tablas import EstiloCeldas
from aplicacion.reportes.nucleo.texto import (
    MESES,
    ConfiguracionTexto,
    escapar,
    fecha_corta,
    fecha_larga,
)


def __getattr__(nombre):
    """Expone las entradas históricas sin introducir dependencias durante la carga del núcleo."""
    if nombre in {"AZUL", "AZUL_CLARO", "GRIS", "VERDE", "ROJO", "DORADO"}:
        return import_module("aplicacion.reportes.diseno_esart").color_institucional(nombre)
    if nombre in {"bloque_firma", "color_institucional", "construir_pdf", "estilos", "tabla"}:
        return getattr(import_module("aplicacion.reportes.diseno_esart"), nombre)
    if nombre in {"REPORTES", "Reporte", "ReporteDesconocido", "generar_documento"}:
        return getattr(import_module("aplicacion.reportes.comun"), nombre)
    if nombre in {"datos_de_ejemplo", "main"}:
        return getattr(import_module("aplicacion.reportes.ejemplos"), nombre)
    raise AttributeError(nombre)


if __name__ == "__main__":
    import sys

    sys.exit(__getattr__("main")(sys.argv[1:]))
