"""Sellado de PDF y confirmación web vinculada a la sesión."""

import hashlib
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from aplicacion.nucleo.errores import ErrorAplicacion
from aplicacion.servicios.ubicacion_firma import (
    UbicacionFirma,
    confirmar_ubicacion,
    estampar_rubrica,
    validar_pagina,
    verificar_confirmacion,
)
from pruebas.test_firma_movil import png


@pytest.fixture
def borrador():
    salida = BytesIO()
    canvas = Canvas(salida, pagesize=(600, 400))
    canvas.drawString(40, 340, "Contenido página uno")
    canvas.showPage()
    canvas.drawString(40, 340, "Contenido página dos")
    canvas.save()
    return salida.getvalue()


@pytest.fixture
def ubicacion():
    return UbicacionFirma(pagina=2, x=0.25, y=0.3, ancho=0.3, alto=0.15)


def test_estampa_en_segunda_pagina_sin_regenerar_el_contenido(borrador, ubicacion):
    original = PdfReader(BytesIO(borrador))
    firmado = PdfReader(BytesIO(estampar_rubrica(borrador, png(), ubicacion)))
    assert [p.extract_text() for p in firmado.pages] == [p.extract_text() for p in original.pages]
    assert firmado.pages[0].get_contents().get_data() == original.pages[0].get_contents().get_data()
    assert len(firmado.pages[0].images) == 0 and len(firmado.pages[1].images) == 1
    assert any(
        operacion == b"cm" and list(operandos) == [180, 0, 0, 60, 150, 220]
        for operandos, operacion in firmado.pages[1].get_contents().operations
    )


def test_rechaza_ubicaciones_invalidas(borrador, ubicacion):
    with pytest.raises(ValidationError, match="dentro de la página"):
        UbicacionFirma(pagina=1, x=0.75, y=0, ancho=0.3, alto=0.2)
    with pytest.raises(ValidationError):
        UbicacionFirma(pagina=1, x=float("nan"), y=0, ancho=0.3, alto=0.2)
    fuera = ubicacion.model_copy(update={"pagina": 3})
    with pytest.raises(ErrorAplicacion, match="no existe"):
        validar_pagina(borrador, fuera)


def test_fastapi_arranca_sin_pypdf_y_solo_bloquea_el_sellado_web():
    programa = """
import sys
sys.modules["pypdf"] = None

from fastapi.testclient import TestClient
from aplicacion.nucleo.errores import ErrorAplicacion
from aplicacion.principal import aplicacion
from aplicacion.servicios.ubicacion_firma import UbicacionFirma, validar_pagina

with TestClient(aplicacion) as cliente:
    respuesta = cliente.get("/api/openapi.json")
    assert respuesta.status_code == 200
    assert "/api/firma-movil/{token}/firmar" in respuesta.json()["paths"]
    assert "/api/firma/solicitudes/{solicitud_id}/firmar" in respuesta.json()["paths"]
    try:
        validar_pagina(b"%PDF-", UbicacionFirma(pagina=1, x=0, y=0, ancho=0.1, alto=0.1))
    except ErrorAplicacion as error:
        assert error.estado_http == 503
        assert error.codigo == "FIRMA_WEB_NO_DISPONIBLE"
        assert "pypdf" not in error.mensaje
        assert "componente PDF" in error.mensaje
    else:
        raise AssertionError("Sin motor de lectura se debe detener el sellado web.")
"""
    subprocess.run(  # noqa: S603
        [sys.executable, "-c", programa],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )


def test_respeta_el_origen_y_dimensiones_del_recorte(borrador):
    escritor = PdfWriter(clone_from=PdfReader(BytesIO(borrador)))
    escritor.pages[0].cropbox.lower_left = (100, 100)
    escritor.pages[0].cropbox.upper_right = (500, 300)
    salida = BytesIO()
    escritor.write(salida)
    ubicacion = UbicacionFirma(pagina=1, x=0.25, y=0.25, ancho=0.3, alto=0.2)
    pagina = PdfReader(BytesIO(estampar_rubrica(salida.getvalue(), png(), ubicacion))).pages[0]
    matrices = [list(operandos) for operandos, op in pagina.get_contents().operations if op == b"cm"]
    assert [1, 0, 0, 1, 100, 100] in matrices
    assert [120, 0, 0, 40, 100, 110] in matrices


def test_confirmacion_requiere_misma_sesion_version_y_huella(ubicacion):
    fila = {
        "id": uuid4(),
        "documento_version_id": uuid4(),
        "firmante_usuario_id": 42,
        "borrador_sha256": "a" * 64,
        "expira_en": datetime.now(UTC) + timedelta(minutes=5),
    }
    sesion = uuid4()
    recibo = confirmar_ubicacion(fila, sesion, ubicacion, b"png")
    assert verificar_confirmacion(recibo, fila, sesion, b"png") == ubicacion
    with pytest.raises(ErrorAplicacion):
        verificar_confirmacion(recibo, fila, sesion, b"otro png")
    variantes = [
        (fila, uuid4()),
        (fila | {"documento_version_id": uuid4()}, sesion),
        (fila | {"borrador_sha256": "b" * 64}, sesion),
        (fila | {"firmante_usuario_id": 43}, sesion),
    ]
    for variante, id_sesion in variantes:
        with pytest.raises(ErrorAplicacion) as error:
            verificar_confirmacion(recibo, variante, id_sesion, b"png")
        assert error.value.codigo == "UBICACION_NO_CONFIRMADA"
    vencido = confirmar_ubicacion(
        fila | {"expira_en": datetime.now(UTC) - timedelta(seconds=1)}, sesion, ubicacion, b"png"
    )
    with pytest.raises(ErrorAplicacion, match="venció"):
        verificar_confirmacion(vencido, fila, sesion, b"png")


@pytest.mark.anyio
async def test_ruta_de_ubicacion_exige_csrf_sesion_y_usa_identidad_del_servidor(
    cliente_api, monkeypatch, ubicacion, borrador, tmp_path
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from aplicacion.base_datos.sesion import obtener_sesion_base_datos
    from aplicacion.principal import aplicacion
    from aplicacion.rutas import firma
    from aplicacion.seguridad import tokens
    from aplicacion.seguridad.sesion_http import (
        NOMBRE_CABECERA_CSRF,
        NOMBRE_COOKIE_CSRF,
        NOMBRE_COOKIE_SESION,
        obtener_usuario_actual,
    )

    archivo = tmp_path / "original.pdf"
    archivo.write_bytes(borrador)
    fila = {
        "id": uuid4(),
        "documento_version_id": uuid4(),
        "firmante_usuario_id": 42,
        "borrador_sha256": hashlib.sha256(borrador).hexdigest(),
        "borrador_ruta": "original.pdf",
        "borrador_vigente": True,
        "estado": "ABIERTA",
        "estado_documento": "PENDIENTE_FIRMA",
        "vencida": False,
        "expira_en": datetime.now(UTC) + timedelta(minutes=5),
    }
    id_sesion = uuid4()
    ruta = f"/api/firma/solicitudes/{fila['id']}/ubicacion"
    datos = ubicacion.model_dump()
    aplicacion.dependency_overrides[obtener_sesion_base_datos] = lambda: None
    aplicacion.dependency_overrides[firma.exigir_estructura_firma] = lambda: None
    buscar = AsyncMock(return_value=fila)
    monkeypatch.setattr(firma.firma_movil, "solicitud_web", buscar)
    monkeypatch.setattr(firma.firma_movil, "exigir_rubrica", lambda *_: b"png")
    monkeypatch.setattr(
        firma, "_persistencia", lambda: SimpleNamespace(directorio_documentos_privados=tmp_path)
    )

    assert (await cliente_api.post(ruta, json=datos)).status_code == 403
    cliente_api.cookies.set(NOMBRE_COOKIE_CSRF, "csrf-pruebas")
    cabeceras = {NOMBRE_CABECERA_CSRF: "csrf-pruebas"}
    assert (await cliente_api.post(ruta, json=datos, headers=cabeceras)).status_code == 401
    with monkeypatch.context() as parche:
        parche.setattr(tokens, "HORAS_VIGENCIA_MAXIMA_TOKEN", -1)
        cliente_api.cookies.set(NOMBRE_COOKIE_SESION, tokens.crear_token_sesion(42, id_sesion))
        expirada = await cliente_api.post(ruta, json=datos, headers=cabeceras)
    assert expirada.status_code == 401 and expirada.json()["error"]["codigo"] == "NO_AUTENTICADO"
    buscar.assert_not_awaited()

    aplicacion.dependency_overrides[obtener_usuario_actual] = lambda: SimpleNamespace(
        id=42, sesion_id=id_sesion
    )
    suplantacion = await cliente_api.post(ruta, json=datos | {"usuario_id": 43}, headers=cabeceras)
    assert suplantacion.status_code == 422
    respuesta = await cliente_api.post(ruta, json=datos, headers=cabeceras)
    assert respuesta.status_code == 200
    assert respuesta.headers["Cache-Control"] == "no-store"
    buscar.assert_awaited_once_with(None, fila["id"], 42)
    assert verificar_confirmacion(respuesta.json()["confirmacion"], fila, id_sesion, b"png") == ubicacion

    fuera = await cliente_api.post(ruta, json=datos | {"x": 0.95}, headers=cabeceras)
    assert fuera.status_code == 422 and fuera.json()["error"]["codigo"] == "DATOS_INVALIDOS"
    pagina = await cliente_api.post(ruta, json=datos | {"pagina": 3}, headers=cabeceras)
    assert pagina.status_code == 422 and pagina.json()["error"]["codigo"] == "PAGINA_INVALIDA"

    archivo.write_bytes(borrador + b"alterado")
    modificado = await cliente_api.post(ruta, json=datos, headers=cabeceras)
    assert modificado.status_code == 503
    assert modificado.json()["error"]["codigo"] == "DOCUMENTO_INTEGRO_NO_VERIFICADO"

    archivo.write_bytes(b"contenido que no es un PDF")
    fila["borrador_sha256"] = hashlib.sha256(archivo.read_bytes()).hexdigest()
    invalido = await cliente_api.post(ruta, json=datos, headers=cabeceras)
    assert invalido.status_code == 422 and invalido.json()["error"]["codigo"] == "PDF_NO_COMPATIBLE"

    with monkeypatch.context() as parche:
        # Simula el import en el proceso web: las demás dependencias permanecen disponibles.
        parche.setitem(sys.modules, "pypdf", None)
        ausente = await cliente_api.post(ruta, json=datos, headers=cabeceras)
    assert ausente.status_code == 503
    assert ausente.json()["error"]["codigo"] == "FIRMA_WEB_NO_DISPONIBLE"


@pytest.mark.parametrize(
    ("rotacion", "matriz"),
    [(90, [0, 1, -1, 0, 500, 100]), (180, [-1, 0, 0, -1, 500, 300]), (270, [0, -1, 1, 0, 100, 300])],
)
def test_estampa_sobre_el_recorte_sin_cambiar_la_rotacion(borrador, ubicacion, rotacion, matriz):
    escritor = PdfWriter(clone_from=PdfReader(BytesIO(borrador)))
    original = escritor.pages[1]
    original.cropbox.lower_left = (100, 100)
    original.cropbox.upper_right = (500, 300)
    original.rotate(rotacion)
    salida = BytesIO()
    escritor.write(salida)
    final = PdfReader(BytesIO(estampar_rubrica(salida.getvalue(), png(), ubicacion)))
    assert len(final.pages) == 2
    pagina = final.pages[1]
    assert pagina.rotation == rotacion
    assert pagina.cropbox == original.cropbox
    assert pagina.mediabox == original.mediabox
    assert pagina.extract_text() == original.extract_text()
    assert len(pagina.images) == 1
    matrices = [list(operandos) for operandos, op in pagina.get_contents().operations if op == b"cm"]
    assert matriz in matrices


@pytest.mark.anyio
async def test_el_endpoint_del_qr_solo_acepta_una_rubrica(cliente_api, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from aplicacion.base_datos.sesion import obtener_sesion_base_datos
    from aplicacion.principal import aplicacion
    from aplicacion.rutas import firma

    sesion = SimpleNamespace(commit=AsyncMock())
    aplicacion.dependency_overrides[obtener_sesion_base_datos] = lambda: sesion
    aplicacion.dependency_overrides[firma.exigir_estructura_firma] = lambda: None
    monkeypatch.setattr(
        firma, "_persistencia", lambda: SimpleNamespace(directorio_documentos_privados=tmp_path)
    )
    recibir = AsyncMock()
    monkeypatch.setattr(firma.firma_movil, "recibir_rubrica", recibir)
    ruta = "/api/firma-movil/token-de-pruebas/firmar"
    datos = {"rubrica_png": "data:image/png;base64,AAAA"}
    assert (await cliente_api.post(ruta, json=datos | {"codigo_totp": "123456"})).status_code == 422
    recibir.assert_not_awaited()
    respuesta = await cliente_api.post(ruta, json=datos)
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "RECIBIDA"}
    recibir.assert_awaited_once_with(sesion, "token-de-pruebas", datos["rubrica_png"], tmp_path)
    sesion.commit.assert_awaited_once()
