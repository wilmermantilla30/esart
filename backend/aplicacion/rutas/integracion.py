"""
Rutas de la API de integración con sistemas externos: /api/integracion/v1 (INT-01).

Contrato: docs/contrato_integracion_vulcano.md. Es una API aparte de la del front:
- Se autentica con una llave de sistema (Authorization: Bearer), por HTTPS y desde IP registradas.
- Las cédulas siempre van en el cuerpo de un POST, nunca en la URL.
- La lógica vive en servicios/integracion.py; aquí solo se validan formatos y se arman respuestas.
"""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from aplicacion.base_datos.sesion import obtener_sesion_base_datos
from aplicacion.esquemas.integracion import (
    PeticionAnular,
    PeticionBuscar,
    PeticionDisparo,
    PeticionLote,
    PeticionRevisar,
    PeticionVerificar,
)
from aplicacion.nucleo.errores import ErrorAplicacion
from aplicacion.seguridad.integracion import (
    ALCANCE_DISPAROS,
    ALCANCE_HABILITACION,
    ALCANCE_PADRON_BUSCAR,
    ALCANCE_PADRON_REVISAR,
    VERSION_CONTRATO,
    ContextoIntegracion,
    requerir_integracion,
)
from aplicacion.servicios import integracion as servicio

PREFIJO_INTEGRACION = "/integracion/v1"
enrutador_integracion = APIRouter(prefix=PREFIJO_INTEGRACION, tags=["Integración con sistemas externos"])

Sesion = Annotated[AsyncSession, Depends(obtener_sesion_base_datos)]
Habilitacion = Annotated[ContextoIntegracion, Depends(requerir_integracion(ALCANCE_HABILITACION))]
Buscar = Annotated[
    ContextoIntegracion, Depends(requerir_integracion(ALCANCE_PADRON_BUSCAR, es_busqueda=True))
]
Revisar = Annotated[ContextoIntegracion, Depends(requerir_integracion(ALCANCE_PADRON_REVISAR))]
Disparos = Annotated[ContextoIntegracion, Depends(requerir_integracion(ALCANCE_DISPAROS))]
CualquierAlcance = Annotated[
    ContextoIntegracion, Depends(requerir_integracion(None, exige_usuario_origen=False))
]

PATRON_ID_REGISTRO = r"^[A-Za-z0-9_-]{1,64}$"
IdRegistro = Annotated[str, Path(pattern=PATRON_ID_REGISTRO, max_length=64)]


def _rechazar_verificacion_por_sistema(sistema) -> None:
    """§4.3: la verificación por sistema de armas está contemplada pero no activa."""
    if sistema is not None:
        raise ErrorAplicacion(
            409,
            "VERIFICACION_POR_SISTEMA_NO_HABILITADA",
            "La verificación por sistema de armas aún no está activa. Consulte sin 'sistema'.",
        )


@enrutador_integracion.get("/salud", summary="Estado de ESART para el sistema externo (§8.4)")
async def consultar_salud(sesion: Sesion, _contexto: CualquierAlcance) -> dict:
    await sesion.execute(text("SELECT 1"))
    return {"estado": "ok", "version_contrato": VERSION_CONTRATO}


@enrutador_integracion.post(
    "/habilitacion/verificar", summary="Habilitación de una cédula, con identidad (§4.1)"
)
async def verificar(
    cuerpo: PeticionVerificar, request: Request, sesion: Sesion, contexto: Habilitacion
) -> dict:
    _rechazar_verificacion_por_sistema(cuerpo.sistema)
    return await servicio.verificar_individual(sesion, request, contexto, cuerpo.cedula)


@enrutador_integracion.post("/habilitacion/lote", summary="Habilitación de hasta 500 cédulas (§4.2)")
async def verificar_lote(
    cuerpo: PeticionLote, request: Request, sesion: Sesion, contexto: Habilitacion
) -> dict:
    _rechazar_verificacion_por_sistema(cuerpo.sistema)
    return await servicio.verificar_lote(sesion, request, contexto, cuerpo.cedulas)


@enrutador_integracion.post("/padron/buscar", summary="Búsqueda en el padrón para crear usuarios (§5)")
async def buscar_padron(cuerpo: PeticionBuscar, request: Request, sesion: Sesion, contexto: Buscar) -> dict:
    return await servicio.buscar_padron(sesion, request, contexto, cuerpo.texto)


@enrutador_integracion.post("/padron/revisar", summary="Revisión de usuarios activos en el padrón (§6)")
async def revisar_padron(
    cuerpo: PeticionRevisar, request: Request, sesion: Sesion, contexto: Revisar
) -> dict:
    return await servicio.revisar_padron(sesion, request, contexto, cuerpo.cedulas)


@enrutador_integracion.put("/disparos/{id_registro}", summary="Entregar o corregir disparos (§7.1)")
async def entregar_disparo(
    id_registro: IdRegistro, cuerpo: PeticionDisparo, request: Request, sesion: Sesion, contexto: Disparos
) -> JSONResponse:
    cuerpo.cedula_comandante = servicio.normalizar_una(cuerpo.cedula_comandante, "cedula_comandante")
    estado_http, respuesta = await servicio.entregar_disparo(sesion, request, contexto, id_registro, cuerpo)
    return JSONResponse(status_code=estado_http, content=respuesta)


@enrutador_integracion.post("/disparos/{id_registro}/anular", summary="Anular un registro de disparos (§7.2)")
async def anular_disparo(
    id_registro: IdRegistro, cuerpo: PeticionAnular, request: Request, sesion: Sesion, contexto: Disparos
) -> dict:
    return await servicio.anular_disparo(
        sesion, request, contexto, id_registro, cuerpo.version, cuerpo.motivo
    )


@enrutador_integracion.get("/disparos/{id_registro}", summary="Consultar un registro de disparos (§7.3)")
async def consultar_disparo(id_registro: IdRegistro, sesion: Sesion, contexto: Disparos) -> dict:
    return await servicio.consultar_disparo(sesion, contexto, id_registro)


def es_ruta_integracion(ruta: str) -> bool:
    return re.match(r"^/api/integracion(/|$)", ruta) is not None
