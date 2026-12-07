"""Datos ficticios y entrada de consola para probar reportes."""

from datetime import date
from pathlib import Path

from aplicacion.reportes.comun import REPORTES, ReporteDesconocido, generar_documento
from aplicacion.reportes.maestro import (
    CriterioDocumento,
    CursoDocumento,
    DatosDocumento,
    DocumentoNoDisponible,
    ErrorGeneracionDocumento,
    ReentrenamientoDocumento,
)


def datos_de_ejemplo() -> DatosDocumento:
    """Artillero ficticio para probar los formatos desde la consola."""
    return DatosDocumento(
        cedula="1024589632",
        grado="SS",
        nombres="Carlos Andrés",
        apellidos="Colorado Gil",
        categoria="SUBOFICIAL",
        unidad="Batallón de Artillería de Campaña N.º 5",
        activo=True,
        resultado="NO_APTO",
        fecha_expedicion=date.today(),
        numero="EJEMPLO-0001",
        expedido_por="consola",
        motivos=["El reentrenamiento venció el 01/10/2026."],
        criterios=[
            CriterioDocumento("Servicio activo", "OBLIGATORIO", True, "Activo"),
            CriterioDocumento(
                "Curso habilitante aprobado (SACLI o SACME)", "ALTERNATIVO", False, "Sin curso"
            ),
            CriterioDocumento("Reentrenamiento vigente (12 meses)", "ALTERNATIVO", False, "Vencido"),
        ],
        cursos=[
            CursoDocumento(
                "Curso básico de artillería", "CBA", "ESART", date(2025, 2, 3), date(2025, 6, 27), True
            ),
        ],
        reentrenamientos=[
            ReentrenamientoDocumento(
                "RT-2025-001", "Campaña", "105 mm", date(2025, 10, 1), date(2026, 10, 1), "VENCIDO"
            ),
        ],
    )


def main(argumentos: list[str]) -> int:
    if len(argumentos) != 2:
        print(f"Uso: python -m aplicacion.reportes.maestro <{'|'.join(REPORTES)}> <salida.pdf>")
        return 2
    opcion, salida = argumentos
    try:
        pdf, _ = generar_documento(opcion, datos_de_ejemplo())
    except (ReporteDesconocido, DocumentoNoDisponible, ErrorGeneracionDocumento) as error:
        print(error)
        return 1
    try:
        Path(salida).write_bytes(pdf)
    except OSError:
        print("No fue posible guardar el PDF en la ubicación indicada.")
        return 1
    print(f"{opcion.upper()}: {len(pdf)} bytes -> {salida}")
    return 0
