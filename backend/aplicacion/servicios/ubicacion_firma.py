"""Ubicación confirmada y estampado de rúbrica sobre el borrador original."""

from __future__ import annotations

import hashlib
import hmac
import logging
import sys
from datetime import UTC, datetime, timedelta
from io import BytesIO
from math import isfinite
from typing import TYPE_CHECKING

import jwt
from pydantic import BaseModel, ConfigDict, Field, model_validator
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from aplicacion.configuracion import obtener_configuracion
from aplicacion.nucleo.errores import ErrorAplicacion

registrador = logging.getLogger(__name__)

if TYPE_CHECKING:
    import pypdf


class UbicacionFirma(BaseModel):
    """Rectángulo como fracción de la página visible, desde la esquina superior izquierda."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    pagina: int = Field(ge=1)
    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    ancho: float = Field(gt=0, le=1)
    alto: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def dentro_de_la_pagina(self):
        if self.x + self.ancho > 1 or self.y + self.alto > 1:
            raise ValueError("La rúbrica debe quedar dentro de la página.")
        return self


def _clave() -> bytes:
    secreto = obtener_configuracion().jwt_clave_secreta.get_secret_value().encode()
    return hmac.digest(secreto, b"ESART ubicacion firma web v1", hashlib.sha256)


def _vinculos(fila, sesion_id, rubrica):
    return {
        "solicitud": str(fila["id"]),
        "version": str(fila["documento_version_id"]),
        "sha256": fila["borrador_sha256"].strip(),
        "firmante": str(fila["firmante_usuario_id"]),
        "sesion": str(sesion_id),
        "rubrica_sha256": hashlib.sha256(rubrica).hexdigest(),
    }


def confirmar_ubicacion(fila, sesion_id, ubicacion, rubrica):
    expira = min(fila["expira_en"], datetime.now(UTC) + timedelta(minutes=15))
    return jwt.encode(
        _vinculos(fila, sesion_id, rubrica) | {"exp": expira, "ubicacion": ubicacion.model_dump()},
        _clave(),
        algorithm="HS256",
    )


def verificar_confirmacion(confirmacion, fila, sesion_id, rubrica) -> UbicacionFirma:
    try:
        vinculos = _vinculos(fila, sesion_id, rubrica)
        datos = jwt.decode(
            confirmacion,
            _clave(),
            algorithms=["HS256"],
            options={"require": ["exp", "ubicacion", *vinculos]},
        )
        if any(datos[clave] != valor for clave, valor in vinculos.items()):
            raise ValueError
        return UbicacionFirma.model_validate(datos["ubicacion"])
    except (jwt.PyJWTError, ValueError):
        raise ErrorAplicacion(
            409, "UBICACION_NO_CONFIRMADA", "La ubicación venció o el borrador cambió. Confirme la ubicación."
        ) from None


def _biblioteca_pdf():
    # La lectura y la fusión solo se requieren en el flujo web posicionado.
    try:
        import pypdf
    except ModuleNotFoundError as error:
        if error.name != "pypdf":
            raise
        registrador.error(
            "FIRMA_PDF_DEPENDENCIA_AUSENTE modulo=pypdf python=%s entorno_virtual=%s",
            sys.version.split()[0],
            sys.prefix != sys.base_prefix,
        )
        raise ErrorAplicacion(
            503,
            "FIRMA_WEB_NO_DISPONIBLE",
            "Falta el componente PDF en el servidor. Contacte al administrador para habilitar la firma web.",
        ) from None
    return pypdf


def abrir_pdf(borrador: bytes) -> pypdf.PdfReader:
    pdf = _biblioteca_pdf()
    try:
        lector = pdf.PdfReader(BytesIO(borrador))
        if lector.is_encrypted:
            raise pdf.errors.PdfReadError("PDF cifrado")
        return lector
    except (pdf.errors.PdfReadError, ValueError):
        raise ErrorAplicacion(422, "PDF_NO_COMPATIBLE", "No fue posible abrir el borrador PDF.") from None


def _pagina_seleccionada(lector: pypdf.PdfReader, ubicacion: UbicacionFirma) -> pypdf.PageObject:
    pdf = _biblioteca_pdf()
    try:
        if ubicacion.pagina > len(lector.pages):
            raise ErrorAplicacion(422, "PAGINA_INVALIDA", "La página seleccionada no existe.")
        return lector.pages[ubicacion.pagina - 1]
    except pdf.errors.PdfReadError:
        raise ErrorAplicacion(422, "PDF_NO_COMPATIBLE", "No fue posible leer las páginas del PDF.") from None


def _geometria_visible(pagina: pypdf.PageObject) -> tuple[float, float, float, float, int]:
    media, recorte = pagina.mediabox, pagina.cropbox
    izquierda, abajo = max(media.left, recorte.left), max(media.bottom, recorte.bottom)
    derecha, arriba = min(media.right, recorte.right), min(media.top, recorte.top)
    if derecha <= izquierda or arriba <= abajo:
        izquierda, abajo, derecha, arriba = media.left, media.bottom, media.right, media.top
    ancho, alto = float(derecha - izquierda), float(arriba - abajo)
    if not all(isfinite(valor) for valor in (izquierda, abajo, ancho, alto)) or min(ancho, alto) <= 0:
        raise ErrorAplicacion(422, "PDF_NO_COMPATIBLE", "La página no tiene un área visible válida.")
    rotacion = pagina.rotation % 360
    if rotacion not in (0, 90, 180, 270):
        raise ErrorAplicacion(422, "PDF_NO_COMPATIBLE", "La rotación de la página no es válida.")
    return float(izquierda), float(abajo), ancho, alto, rotacion


def validar_pagina(borrador: bytes, ubicacion: UbicacionFirma) -> None:
    _geometria_visible(_pagina_seleccionada(abrir_pdf(borrador), ubicacion))


def estampar_rubrica(borrador: bytes, rubrica: bytes, ubicacion: UbicacionFirma) -> bytes:
    lector = abrir_pdf(borrador)
    x, y, ancho, alto, rotacion = _geometria_visible(_pagina_seleccionada(lector, ubicacion))
    pdf = _biblioteca_pdf()
    escritor = pdf.PdfWriter(clone_from=lector)
    pagina = escritor.pages[ubicacion.pagina - 1]
    matrices = {
        0: (1, 0, 0, 1, x, y),
        90: (0, 1, -1, 0, x + ancho, y),
        180: (-1, 0, 0, -1, x + ancho, y + alto),
        270: (0, -1, 1, 0, x, y + alto),
    }
    ancho_visible, alto_visible = (alto, ancho) if rotacion in (90, 270) else (ancho, alto)
    capa = BytesIO()
    canvas = Canvas(capa, pagesize=(ancho_visible, alto_visible))
    canvas.drawImage(
        ImageReader(BytesIO(rubrica)),
        ubicacion.x * ancho_visible,
        (1 - ubicacion.y - ubicacion.alto) * alto_visible,
        ubicacion.ancho * ancho_visible,
        ubicacion.alto * alto_visible,
        preserveAspectRatio=True,
        mask="auto",
    )
    canvas.save()
    pagina.merge_transformed_page(pdf.PdfReader(capa).pages[0], matrices[rotacion])
    salida = BytesIO()
    escritor.write(salida)
    resultado = salida.getvalue()
    if len(abrir_pdf(resultado).pages) != len(lector.pages):
        raise ErrorAplicacion(422, "PDF_NO_COMPATIBLE", "El PDF cambió su número de páginas.")
    return resultado
