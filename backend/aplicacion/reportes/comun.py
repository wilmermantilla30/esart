"""Coordinador de reportes y contrato de respuesta PDF."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from types import MappingProxyType

from aplicacion.reportes import certificacion, diploma, maestro, oficio_remisorio

# Compatibilidad para consumidores que importaban el contrato desde este modulo.
CriterioDocumento = maestro.CriterioDocumento
CursoDocumento = maestro.CursoDocumento
DatosDocumento = maestro.DatosDocumento
DocumentoNoDisponible = maestro.DocumentoNoDisponible
FirmaDocumento = maestro.FirmaDocumento
HistorialCursoDocumento = maestro.HistorialCursoDocumento
MateriaDocumento = maestro.MateriaDocumento
ReentrenamientoDocumento = maestro.ReentrenamientoDocumento
datos_a_json = maestro.datos_a_json
datos_desde_json = maestro.datos_desde_json
fecha_larga = maestro.fecha_larga


def __getattr__(nombre):
    if nombre in {
        "AZUL",
        "AZUL_CLARO",
        "CIUDAD",
        "DORADO",
        "ESCUELA",
        "ESCUELA_TEXTO",
        "FIRMANTE_CARGO",
        "FIRMANTE_NOMBRE",
        "GRIS",
        "INSTITUCION",
        "LEMA",
        "MESES",
        "ROJO",
        "SISTEMA",
        "VERDE",
        "bloque_firma",
        "construir_pdf",
        "escapar",
        "estilos",
        "fecha_corta",
        "tabla",
    }:
        return getattr(maestro, nombre)
    raise AttributeError(nombre)


@dataclass(frozen=True)
class Reporte:
    nombre: str  # texto para el selector del front
    archivo: str  # prefijo del nombre del PDF
    generar: Callable[[DatosDocumento], bytes]


REPORTES = MappingProxyType(
    {
        "DIPLOMA": Reporte("Diploma", "diploma", diploma.generar),
        "OFICIO_REMISORIO": Reporte("Oficio remisorio", "oficio_remisorio", oficio_remisorio.generar),
        "CERTIFICACION": Reporte("Certificación", "certificacion", certificacion.generar),
    }
)


class ReporteDesconocido(ValueError):
    """La opción recibida no está en REPORTES."""


def generar_documento(opcion: str, datos: DatosDocumento) -> tuple[bytes, str]:
    """
    Genera el PDF de la opción indicada. Devuelve (bytes del PDF, nombre de archivo sugerido).

    Lanza ReporteDesconocido si la opción no existe y DocumentoNoDisponible si el documento no
    aplica a este artillero (por ejemplo, diploma sin curso aprobado).
    """
    clave = (opcion or "").strip().upper()
    reporte = REPORTES.get(clave)
    if reporte is None:
        raise ReporteDesconocido(f"Opción de reporte desconocida: {opcion!r}. Use {', '.join(REPORTES)}.")
    # La cédula puede venir enmascarada (****1234): el nombre del archivo solo usa caracteres seguros.
    sufijo = re.sub(r"[^0-9A-Za-z]", "", datos.cedula)[-10:] or "artillero"
    return reporte.generar(datos), f"{reporte.archivo}_{sufijo}.pdf"
