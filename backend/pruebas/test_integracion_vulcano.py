"""
Pruebas de la API de integración con sistemas externos (INT-01, docs/contrato_integracion_vulcano.md).

- Sin base de datos: lotes de cédulas, búsqueda, campos de habilitación, límites, IP y llaves.
- Con PostgreSQL (ESART_URL_BD_INTEGRACION, migración p0028): autenticación, datos mínimos de cada
  respuesta, auditoría por cédula e idempotencia de los disparos. Los militares se crean con cédulas
  que empiezan por 97 (nunca chocan con las simuladas ni con las de otras pruebas) y todo se revierte.
"""

import uuid
from datetime import date, timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import text

from aplicacion.nucleo.errores import ErrorAplicacion
from aplicacion.principal import aplicacion
from aplicacion.seguridad import integracion as seguridad
from aplicacion.servicios import integracion as servicio
from aplicacion.servicios.habilitacion import ParametrosHabilitacion
from herramientas.cargar_datos_simulados import insertar_militar, preparar_contexto
from herramientas.llaves_integracion import DatosInvalidos, crear_llave, revocar_llave, validar_datos
from pruebas.test_login_hu05 import requiere_postgresql, sesion_bd  # noqa: F401

pytestmark = pytest.mark.anyio

PARAMETROS = ParametrosHabilitacion(["SACLI", "SACME"], 12, 60, True)


@pytest.fixture(autouse=True)
def limites_limpios():
    seguridad.limitador.reiniciar()
    yield
    seguridad.limitador.reiniciar()


# --- Sin base de datos --------------------------------------------------------------


def test_lote_normaliza_conserva_orden_y_quita_repetidas():
    assert servicio.normalizar_lote(["1.234.567", "98765", "1234567"]) == ["1234567", "98765"]


def test_lote_invalido_informa_todas_las_posiciones():
    with pytest.raises(ErrorAplicacion) as error:
        servicio.normalizar_lote(["12345", "abc", "1" * 16])
    assert error.value.estado_http == 422
    assert [c["campo"] for c in error.value.detalle["campos"]] == ["cedulas.1", "cedulas.2"]


def test_lote_de_mas_de_500_responde_413():
    with pytest.raises(ErrorAplicacion) as error:
        servicio.normalizar_lote([f"{10000 + i}" for i in range(501)])
    assert error.value.estado_http == 413 and error.value.codigo == "LOTE_DEMASIADO_GRANDE"


def test_busqueda_por_cedula_o_por_palabras_sin_tildes():
    assert servicio.interpretar_busqueda(" 1.012.345.678 ") == ("CEDULA", "1012345678")
    assert servicio.interpretar_busqueda("Pérez GÓMEZ") == ("NOMBRE", ["perez", "gomez"])


@pytest.mark.parametrize("texto", ["ez", "pe go", "1234", "%%%", "a" * 61])
def test_busqueda_demasiado_corta_o_invalida_responde_422(texto):
    with pytest.raises(ErrorAplicacion) as error:
        servicio.interpretar_busqueda(texto)
    assert error.value.estado_http == 422


def _fila(**valores):
    base = {
        "activo": True,
        "fecha_curso": None,
        "codigo_curso": None,
        "curso_en_progreso": False,
        "codigo_en_progreso": None,
        "reentrenamiento_vence": None,
        "reentrenamiento_vigente": False,
        "reentrenamiento_por_vencer": False,
        "resultado": "NO_APTO",
        "hoy": date(2026, 12, 11),
    }
    return SimpleNamespace(**{**base, **valores})


def test_habilitacion_vence_solo_si_el_apto_depende_del_reentrenamiento():
    por_reentrenamiento = _fila(
        reentrenamiento_vence=date(2027, 1, 20),
        reentrenamiento_vigente=True,
        reentrenamiento_por_vencer=True,
        resultado="APTO",
    )
    assert servicio.resultado_habilitacion(por_reentrenamiento, PARAMETROS) == {
        "resultado": "APTO",
        "motivos": [],
        "reentrenamiento": {"vence": "2027-01-20", "estado": "POR_VENCER"},
        "habilitacion_vence": "2027-01-20",
    }
    por_curso = _fila(fecha_curso=date(2024, 3, 16), codigo_curso="SACLI", resultado="APTO")
    resultado = servicio.resultado_habilitacion(por_curso, PARAMETROS)
    assert resultado["habilitacion_vence"] is None and resultado["reentrenamiento"] is None
    vencido = _fila(reentrenamiento_vence=date(2026, 9, 17))
    resultado = servicio.resultado_habilitacion(vencido, PARAMETROS)
    assert resultado["reentrenamiento"] == {"vence": "2026-09-17", "estado": "VENCIDO"}
    assert "Reentrenamiento vencido el 17-sep-2026." in resultado["motivos"]


def test_limitador_por_ventana():
    limitador = seguridad.LimitadorVentana()
    assert limitador.registrar("x", 2) is None
    assert limitador.registrar("x", 2) is None
    assert limitador.registrar("x", 2) >= 1
    assert limitador.registrar("otra", 2) is None


def test_ip_permitida_por_direccion_o_red():
    assert seguridad._ip_permitida("10.0.0.5", ["10.0.0.5/32"])  # noqa: SLF001
    assert seguridad._ip_permitida("10.0.0.7", ["10.0.0.0/24"])  # noqa: SLF001
    assert not seguridad._ip_permitida("10.0.1.7", ["10.0.0.0/24"])  # noqa: SLF001
    assert not seguridad._ip_permitida(None, ["10.0.0.0/24"])  # noqa: SLF001


def test_llave_nueva_tiene_formato_y_huella_sha256():
    llave, huella = seguridad.generar_llave()
    assert seguridad.PATRON_BEARER.match(f"Bearer {llave}")
    assert huella == seguridad.huella_de_llave(llave) and len(huella) == 64
    assert llave not in huella


def test_comando_de_llaves_valida_antes_de_tocar_la_base():
    assert validar_datos("VULCANO", "vulcano-2026-12", ["10.0.0.5"], None) == (
        ["10.0.0.5/32"],
        list(seguridad.ALCANCES),
    )
    for argumentos in (
        ("vulcano", "vulcano-1", ["10.0.0.5"], None),
        ("VULCANO", "Vulcano 1", ["10.0.0.5"], None),
        ("VULCANO", "vulcano-1", [], None),
        ("VULCANO", "vulcano-1", ["10.0.0.0/16"], None),
        ("VULCANO", "vulcano-1", ["10.0.0.5"], ["BORRAR_TODO"]),
    ):
        with pytest.raises(DatosInvalidos):
            validar_datos(*argumentos)


# --- Con PostgreSQL -------------------------------------------------------------------

USUARIO_ORIGEN = "jperez"


@pytest.fixture
async def cliente_https():
    """Cliente en memoria por HTTPS (la integración rechaza HTTP). Su IP es 127.0.0.1."""
    transporte = httpx.ASGITransport(app=aplicacion)
    async with httpx.AsyncClient(transport=transporte, base_url="https://pruebas") as cliente:
        yield cliente
    aplicacion.dependency_overrides.clear()


async def nueva_llave(sesion, ips=("127.0.0.1",), alcances=None) -> str:
    return await crear_llave(
        sesion, sistema="VULCANO", nombre=f"prueba-{uuid.uuid4().hex[:12]}", ips=list(ips), alcances=alcances
    )


def cabeceras(llave: str, usuario: str | None = USUARIO_ORIGEN, **extra) -> dict:
    resultado = {"Authorization": f"Bearer {llave}", **extra}
    if usuario is not None:
        resultado["X-Usuario-Origen"] = usuario
    return resultado


CASOS = {
    "sacli": {"cursos": [("SACLI", -975, True)], "reentrenamiento": None, "activo": True},
    "reentrenamiento": {"cursos": [], "reentrenamiento": -90, "activo": True},
    "vencido": {"cursos": [], "reentrenamiento": -425, "activo": True},
    "inactivo": {"cursos": [("SACME", -700, True)], "reentrenamiento": None, "activo": False},
}


async def crear_militar(sesion, caso: str, numero: int, apellidos: str = "Integración Vulcano") -> str:
    cedula = f"97{numero:08d}"
    militar = {
        "cedula": cedula,
        "grado": "CP",
        "nombres": f"Prueba {caso.title()}",
        "apellidos": apellidos,
        "genero": "M",
        "categoria": "SUBOFICIAL",
        "unidad": "SIM-BAART3",
        **CASOS[caso],
    }
    await insertar_militar(sesion, await preparar_contexto(sesion), militar)
    return cedula


async def eventos(sesion, accion: str, documento: str | None = None) -> list:
    consulta = "SELECT * FROM esart.auditoria_eventos WHERE accion = :accion"
    valores = {"accion": accion}
    if documento:
        consulta += " AND numero_documento_consultado = :documento"
        valores["documento"] = documento
    return (await sesion.execute(text(consulta + " ORDER BY id"), valores)).all()


@requiere_postgresql
async def test_rechaza_sin_llave_por_http_desde_otra_ip_sin_alcance_o_revocada(cliente_https, sesion_bd):  # noqa: F811
    ruta = "/api/integracion/v1/padron/revisar"
    cuerpo = {"cedulas": ["9700000001"]}

    sin_llave = await cliente_https.post(ruta, json=cuerpo, headers={"X-Usuario-Origen": USUARIO_ORIGEN})
    assert sin_llave.status_code == 401 and sin_llave.json()["error"]["codigo"] == "NO_AUTENTICADO"

    llave = await nueva_llave(sesion_bd)
    transporte = httpx.ASGITransport(app=aplicacion)
    async with httpx.AsyncClient(transport=transporte, base_url="http://pruebas") as cliente_http:
        por_http = await cliente_http.post(ruta, json=cuerpo, headers=cabeceras(llave))
    assert por_http.status_code == 403

    otra_ip = await nueva_llave(sesion_bd, ips=("10.99.0.1",))
    assert (await cliente_https.post(ruta, json=cuerpo, headers=cabeceras(otra_ip))).status_code == 403

    solo_habilitacion = await nueva_llave(sesion_bd, alcances=["HABILITACION_CONSULTAR"])
    assert (
        await cliente_https.post(ruta, json=cuerpo, headers=cabeceras(solo_habilitacion))
    ).status_code == 403

    revocada = await nueva_llave(sesion_bd)
    nombre = await sesion_bd.scalar(
        text("SELECT nombre FROM esart_ref.credenciales_integracion ORDER BY id DESC LIMIT 1")
    )
    assert await revocar_llave(sesion_bd, nombre)
    assert (await cliente_https.post(ruta, json=cuerpo, headers=cabeceras(revocada))).status_code == 401

    # Una llave de integración no abre la API del front.
    assert (await cliente_https.get("/api/auth/yo", headers=cabeceras(llave))).status_code == 401

    denegados = await eventos(sesion_bd, "INTEGRACION_ACCESO_DENEGADO")
    assert {e.resultado for e in denegados[-5:]} == {"NO_AUTENTICADO", "SIN_PERMISO"}


@requiere_postgresql
async def test_exige_usuario_de_origen_y_devuelve_cabeceras_del_contrato(cliente_https, sesion_bd):  # noqa: F811
    llave = await nueva_llave(sesion_bd)
    ruta = "/api/integracion/v1/padron/revisar"
    sin_usuario = await cliente_https.post(
        ruta, json={"cedulas": ["9700000001"]}, headers=cabeceras(llave, None)
    )
    assert sin_usuario.status_code == 422

    id_peticion = str(uuid.uuid4())
    respuesta = await cliente_https.post(
        ruta, json={"cedulas": ["9700000001"]}, headers=cabeceras(llave, **{"X-Id-Peticion": id_peticion})
    )
    assert respuesta.status_code == 200
    assert respuesta.headers["X-Contrato-Version"] == seguridad.VERSION_CONTRATO
    assert respuesta.headers["X-Id-Peticion"] == id_peticion
    assert respuesta.headers["Cache-Control"] == "no-store"

    salud = await cliente_https.get("/api/integracion/v1/salud", headers=cabeceras(llave, None))
    assert salud.json() == {"estado": "ok", "version_contrato": seguridad.VERSION_CONTRATO}


@requiere_postgresql
async def test_verificar_individual_con_identidad_y_datos_minimos(cliente_https, sesion_bd):  # noqa: F811
    llave = await nueva_llave(sesion_bd)
    cedula = await crear_militar(sesion_bd, "reentrenamiento", 1)
    inactivo = await crear_militar(sesion_bd, "inactivo", 2)
    ruta = "/api/integracion/v1/habilitacion/verificar"

    respuesta = await cliente_https.post(ruta, json={"cedula": cedula}, headers=cabeceras(llave))
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert set(cuerpo) == {
        "nombre_completo",
        "grado",
        "resultado",
        "motivos",
        "reentrenamiento",
        "habilitacion_vence",
        "evaluado_en",
    }
    assert cuerpo["resultado"] == "APTO" and cuerpo["grado"] == "CP"
    assert cuerpo["habilitacion_vence"] == cuerpo["reentrenamiento"]["vence"]
    assert cuerpo["evaluado_en"].endswith("Z")

    cuerpo_inactivo = (
        await cliente_https.post(ruta, json={"cedula": inactivo}, headers=cabeceras(llave))
    ).json()
    assert cuerpo_inactivo["resultado"] == "NO_APTO"
    assert "El militar figura como inactivo." in cuerpo_inactivo["motivos"]

    no_existe = await cliente_https.post(ruta, json={"cedula": "9799999999"}, headers=cabeceras(llave))
    assert no_existe.status_code == 404 and no_existe.json()["error"]["codigo"] == "ARTILLERO_NO_ENCONTRADO"

    por_sistema = await cliente_https.post(
        ruta,
        json={"cedula": cedula, "sistema": {"tipo": "OBUS", "calibre": "105MM"}},
        headers=cabeceras(llave),
    )
    assert por_sistema.status_code == 409
    assert por_sistema.json()["error"]["codigo"] == "VERIFICACION_POR_SISTEMA_NO_HABILITADA"

    evento = (await eventos(sesion_bd, "INTEGRACION_VERIFICACION", cedula))[-1]
    assert evento.usuario_id is None and evento.nombre_usuario == f"VULCANO:{USUARIO_ORIGEN}"
    assert evento.resultado == "APTO" and evento.detalle["usuario_origen"] == USUARIO_ORIGEN
    assert (await eventos(sesion_bd, "INTEGRACION_VERIFICACION", "9799999999"))[
        -1
    ].resultado == "NO_ENCONTRADO"


@requiere_postgresql
async def test_lote_en_orden_sin_identidad_y_un_evento_por_cedula(cliente_https, sesion_bd):  # noqa: F811
    llave = await nueva_llave(sesion_bd)
    sacli = await crear_militar(sesion_bd, "sacli", 3)
    vencido = await crear_militar(sesion_bd, "vencido", 4)
    ruta = "/api/integracion/v1/habilitacion/lote"

    respuesta = await cliente_https.post(
        ruta, json={"cedulas": [vencido, "9799999998", sacli, vencido]}, headers=cabeceras(llave)
    )
    assert respuesta.status_code == 200, respuesta.text
    resultados = respuesta.json()["resultados"]
    assert [r["cedula"] for r in resultados] == [vencido, "9799999998", sacli]
    assert resultados[1] == {"cedula": "9799999998", "encontrado": False}
    assert resultados[0]["resultado"] == "NO_APTO" and resultados[0]["reentrenamiento"]["estado"] == "VENCIDO"
    assert resultados[2]["resultado"] == "APTO" and resultados[2]["habilitacion_vence"] is None
    assert all("nombre_completo" not in r and "grado" not in r for r in resultados)

    lote = await eventos(sesion_bd, "INTEGRACION_VERIFICACION")
    ultimos = lote[-3:]
    assert [e.numero_documento_consultado for e in ultimos] == [vencido, "9799999998", sacli]
    assert len({e.detalle["id_peticion"] for e in ultimos}) == 1

    invalido = await cliente_https.post(ruta, json={"cedulas": [sacli, "x1"]}, headers=cabeceras(llave))
    assert invalido.status_code == 422
    grande = await cliente_https.post(
        ruta, json={"cedulas": [f"{10000 + i}" for i in range(501)]}, headers=cabeceras(llave)
    )
    assert grande.status_code == 413 and grande.json()["error"]["codigo"] == "LOTE_DEMASIADO_GRANDE"
    campo_de_mas = await cliente_https.post(
        ruta, json={"cedulas": [sacli], "incluir_cursos": True}, headers=cabeceras(llave)
    )
    assert campo_de_mas.status_code == 422


@requiere_postgresql
async def test_busqueda_en_el_padron_limitada_y_auditada(cliente_https, sesion_bd, monkeypatch):  # noqa: F811
    llave = await nueva_llave(sesion_bd)
    for numero in range(10, 22):
        await crear_militar(sesion_bd, "sacli", numero, apellidos="Zúñiga Búsqueda")
    inactivo = await crear_militar(sesion_bd, "inactivo", 30, apellidos="Únicoapellido Prueba")
    ruta = "/api/integracion/v1/padron/buscar"

    muchos = (await cliente_https.post(ruta, json={"texto": "zuniga busq"}, headers=cabeceras(llave))).json()
    assert len(muchos["resultados"]) == 10 and muchos["truncado"] is True
    assert set(muchos["resultados"][0]) == {"cedula", "nombre_completo", "grado", "unidad", "activo"}

    por_cedula = (await cliente_https.post(ruta, json={"texto": inactivo}, headers=cabeceras(llave))).json()
    assert [r["cedula"] for r in por_cedula["resultados"]] == [inactivo]
    assert por_cedula["resultados"][0]["activo"] is False

    parcial = (await cliente_https.post(ruta, json={"texto": inactivo[:-1]}, headers=cabeceras(llave))).json()
    assert parcial["resultados"] == []
    assert (await eventos(sesion_bd, "INTEGRACION_BUSQUEDA_PADRON"))[-1].resultado == "SIN_RESULTADOS"

    monkeypatch.setattr(seguridad, "BUSQUEDAS_POR_MINUTO", 3)
    limitada = await cliente_https.post(ruta, json={"texto": "unicoapellido"}, headers=cabeceras(llave))
    assert limitada.status_code == 429 and int(limitada.headers["Retry-After"]) >= 1


@requiere_postgresql
async def test_revision_del_padron(cliente_https, sesion_bd):  # noqa: F811
    llave = await nueva_llave(sesion_bd)
    activo = await crear_militar(sesion_bd, "sacli", 40)
    inactivo = await crear_militar(sesion_bd, "inactivo", 41)
    respuesta = await cliente_https.post(
        "/api/integracion/v1/padron/revisar",
        json={"cedulas": [activo, inactivo, "9799999997"]},
        headers=cabeceras(llave, "SISTEMA:revision"),
    )
    assert respuesta.status_code == 200
    resultados = respuesta.json()["resultados"]
    assert set(resultados[0]) == {"cedula", "encontrado", "activo", "grado", "unidad"}
    assert resultados[0]["activo"] is True and resultados[0]["unidad"]["sigla"] == "SIM-BAART3"
    assert resultados[1]["activo"] is False
    assert resultados[2] == {"cedula": "9799999997", "encontrado": False}
    evento = (await eventos(sesion_bd, "INTEGRACION_REVISION_PADRON", inactivo))[-1]
    assert evento.resultado == "INACTIVO" and evento.nombre_usuario == "VULCANO:SISTEMA:revision"


def disparo(cedula: str, version: int = 1, cantidad: int = 12, **extra) -> dict:
    return {
        "version": version,
        "cedula_comandante": cedula,
        "sistema": {"tipo": "OBUS", "modelo": "LG1 MK III", "calibre": "105MM", "numero_serie": "639"},
        "fecha": (date.today() - timedelta(days=1)).isoformat(),
        "cantidad": cantidad,
        "naturaleza": "ENTRENAMIENTO",
        "unidad": {"sigla": "SIM-BAART3", "nombre": "Unidad no conciliable"},
        **extra,
    }


@requiere_postgresql
async def test_disparos_sin_duplicar_corregir_y_anular(cliente_https, sesion_bd):  # noqa: F811
    llave = await nueva_llave(sesion_bd)
    cedula = await crear_militar(sesion_bd, "sacli", 50)
    otro = await crear_militar(sesion_bd, "sacli", 51)
    id_registro = str(uuid.uuid4())
    ruta = f"/api/integracion/v1/disparos/{id_registro}"

    creado = await cliente_https.put(ruta, json=disparo(cedula), headers=cabeceras(llave))
    assert creado.status_code == 201, creado.text
    assert creado.json()["estado"] == "VIGENTE" and creado.json()["unidad_conciliada"] is True

    reenvio = await cliente_https.put(ruta, json=disparo(cedula), headers=cabeceras(llave))
    assert reenvio.status_code == 200
    total = await sesion_bd.scalar(
        text("SELECT count(*) FROM esart.disparos_atribuidos WHERE id_registro = :id"), {"id": id_registro}
    )
    assert total == 1

    conflicto = await cliente_https.put(ruta, json=disparo(cedula, cantidad=13), headers=cabeceras(llave))
    assert conflicto.status_code == 409 and conflicto.json()["error"]["codigo"] == "CONFLICTO_DE_VERSION"

    corregido = await cliente_https.put(
        ruta, json=disparo(otro, version=2, cantidad=13), headers=cabeceras(llave)
    )
    assert corregido.status_code == 200 and corregido.json()["version"] == 2
    vieja = await cliente_https.put(ruta, json=disparo(cedula), headers=cabeceras(llave))
    assert vieja.status_code == 409 and vieja.json()["error"]["detalle"]["version_actual"] == 2

    consultado = (await cliente_https.get(ruta, headers=cabeceras(llave))).json()
    assert consultado["cedula_comandante"] == otro and consultado["cantidad"] == 13

    anular = {"version": 3, "motivo": "Registro duplicado en Vulcano."}
    anulado = await cliente_https.post(f"{ruta}/anular", json=anular, headers=cabeceras(llave))
    assert anulado.status_code == 200 and anulado.json()["estado"] == "ANULADO"
    assert (
        await cliente_https.post(f"{ruta}/anular", json=anular, headers=cabeceras(llave))
    ).status_code == 200
    despues = await cliente_https.put(ruta, json=disparo(otro, version=4), headers=cabeceras(llave))
    assert despues.status_code == 409 and despues.json()["error"]["codigo"] == "REGISTRO_ANULADO"

    resultados = [e.resultado for e in await eventos(sesion_bd, "INTEGRACION_DISPAROS")][-8:]
    assert resultados == [
        "RECIBIDO",
        "SIN_CAMBIOS",
        "RECHAZADO",
        "CORREGIDO",
        "RECHAZADO",
        "ANULADO",
        "SIN_CAMBIOS",
        "RECHAZADO",
    ]
    correccion = [e for e in await eventos(sesion_bd, "INTEGRACION_DISPAROS") if e.resultado == "CORREGIDO"][
        -1
    ]
    assert set(correccion.detalle["cambios"]) == {"cedula_comandante", "cantidad"}


@requiere_postgresql
async def test_disparos_rechazan_datos_de_mas_fechas_y_cedulas_fuera_del_padron(cliente_https, sesion_bd):  # noqa: F811
    llave = await nueva_llave(sesion_bd)
    cedula = await crear_militar(sesion_bd, "sacli", 60)
    ruta = f"/api/integracion/v1/disparos/{uuid.uuid4()}"

    operacional = await cliente_https.put(
        ruta, json=disparo(cedula, coordenadas={"lat": 4.6, "lon": -74.1}), headers=cabeceras(llave)
    )
    assert operacional.status_code == 422
    futura = await cliente_https.put(
        ruta,
        json={**disparo(cedula), "fecha": (date.today() + timedelta(days=2)).isoformat()},
        headers=cabeceras(llave),
    )
    assert futura.status_code == 422
    fuera = await cliente_https.put(ruta, json=disparo("9799999996"), headers=cabeceras(llave))
    assert fuera.status_code == 404 and fuera.json()["error"]["codigo"] == "ARTILLERO_NO_ENCONTRADO"
    assert (
        await cliente_https.put(
            "/api/integracion/v1/disparos/id con espacios", json=disparo(cedula), headers=cabeceras(llave)
        )
    ).status_code == 422
    assert (await cliente_https.get(ruta, headers=cabeceras(llave))).status_code == 404
