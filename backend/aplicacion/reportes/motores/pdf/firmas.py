"""Composición visual de una firma, independiente del proceso de firma."""

from reportlab.platypus import Paragraph, Spacer

from aplicacion.reportes.motores.pdf.recursos import agrupar_firma, imagen
from aplicacion.reportes.nucleo.texto import escapar


def representar_firma(
    *,
    nombre,
    cargo,
    estilo_nombre,
    estilo_cargo,
    rubrica=None,
    dimensiones_rubrica=None,
    alineacion_rubrica="CENTER",
    linea=None,
    estilo_linea=None,
    detalle=None,
    estilo_detalle=None,
    espacio=0,
    nombre_negrita=False,
    rubrica_validada=False,
):
    """Agrupa los elementos elegidos por el generador en su posición dentro del flujo."""
    elementos = [Spacer(1, espacio)] if espacio else []
    if rubrica is not None:
        if dimensiones_rubrica is None:
            raise ValueError("Indique las dimensiones de la rúbrica.")
        ancho, alto = dimensiones_rubrica
        elementos.append(
            imagen(
                rubrica, ancho=ancho, alto=alto, alineacion=alineacion_rubrica, validar=not rubrica_validada
            )
        )
    if linea is not None:
        elementos.append(Paragraph(escapar(linea), estilo_linea or estilo_nombre))
    nombre = escapar(nombre)
    elementos.extend(
        [
            Paragraph(f"<b>{nombre}</b>" if nombre_negrita else nombre, estilo_nombre),
            Paragraph(escapar(cargo), estilo_cargo),
        ]
    )
    if detalle is not None:
        elementos.append(Paragraph(escapar(detalle), estilo_detalle or estilo_cargo))
    return agrupar_firma(elementos)


def representar_rubrica(
    firma,
    *,
    nombre,
    cargo,
    espacio_sin_firma,
    espacio_con_firma,
    formatear_detalle=None,
    **opciones,
):
    """Elige datos firmados o un rótulo provisional y mantiene configurable su presentación."""
    if firma is None:
        return representar_firma(nombre=nombre, cargo=cargo, espacio=espacio_sin_firma, **opciones)
    return representar_firma(
        nombre=firma.firmante,
        cargo=firma.cargo,
        rubrica=firma.rubrica_png,
        rubrica_validada=True,
        detalle=None if formatear_detalle is None else formatear_detalle(firma),
        espacio=espacio_con_firma,
        **opciones,
    )
