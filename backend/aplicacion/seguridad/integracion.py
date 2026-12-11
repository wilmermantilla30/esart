"""
Autenticación de sistema a sistema para la API de integración (contrato de integración §2).

- La llave viaja en "Authorization: Bearer esart_int_..." y solo por HTTPS.
- ESART guarda solo la huella SHA-256 de la llave; se busca por huella (la llave tiene 256 bits
  aleatorios, así que una huella rápida basta: no hay contraseña que adivinar).
- Cada llave tiene alcances (qué rutas puede usar) y una lista de IP permitidas.
- Límites por credencial: peticiones por minuto, búsquedas por minuto y peticiones simultáneas.
- Un acceso denegado (401/403) queda en la auditoría como INTEGRACION_ACCESO_DENEGADO.
"""

import asyncio
import hashlib
import ipaddress
import re
import secrets
import time
import uuid
from collections import deque
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from aplicacion.base_datos.sesion import obtener_sesion_base_datos
from aplicacion.configuracion import obtener_configuracion
from aplicacion.nucleo.errores import ErrorAplicacion
from aplicacion.seguridad.sesion_http import obtener_ip_cliente
from aplicacion.servicios import auditoria

VERSION_CONTRATO = "0.1"
PREFIJO_LLAVE = "esart_int_"
BYTES_LLAVE = 32

ALCANCE_HABILITACION = "HABILITACION_CONSULTAR"
ALCANCE_PADRON_BUSCAR = "PADRON_BUSCAR"
ALCANCE_PADRON_REVISAR = "PADRON_REVISAR"
ALCANCE_DISPAROS = "DISPAROS_ENTREGAR"
ALCANCES = (ALCANCE_HABILITACION, ALCANCE_PADRON_BUSCAR, ALCANCE_PADRON_REVISAR, ALCANCE_DISPAROS)

# Límites del contrato (§8.2).
PETICIONES_POR_MINUTO = 300
BUSQUEDAS_POR_MINUTO = 20
PETICIONES_SIMULTANEAS = 10
BYTES_MAXIMOS_CUERPO = 64 * 1024
SEGUNDOS_VENTANA = 60
# El último uso de una llave se guarda como mucho una vez cada 5 minutos (evita escribir en cada petición).
SEGUNDOS_ENTRE_REGISTROS_DE_USO = 300

PATRON_USUARIO_ORIGEN = re.compile(r"^[A-Za-z0-9._@:-]{1,60}$")
PATRON_ID_PETICION = re.compile(r"^[0-9a-fA-F-]{36}$")
PATRON_BEARER = re.compile(r"^Bearer (esart_int_[A-Za-z0-9_-]{43})$")

MENSAJE_NO_AUTENTICADO = "Credencial de integración inválida."
MENSAJE_SIN_PERMISO = "La credencial no tiene permiso para esta acción."


def generar_llave() -> tuple[str, str]:
    """Llave nueva y su huella. La llave se muestra una sola vez; en la base solo va la huella."""
    llave = PREFIJO_LLAVE + secrets.token_urlsafe(BYTES_LLAVE)
    return llave, huella_de_llave(llave)


def huella_de_llave(llave: str) -> str:
    return hashlib.sha256(llave.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class ContextoIntegracion:
    """Quién hace la petición: la credencial del sistema y el usuario de ese sistema que la origina."""

    credencial_id: int
    credencial: str
    sistema: str
    usuario_origen: str
    id_peticion: str
    ip: str

    @property
    def nombre_auditoria(self) -> str:
        """Como aparece en la columna nombre_usuario de la auditoría: VULCANO:jperez."""
        return f"{self.sistema}:{self.usuario_origen}"

    def detalle_auditoria(self, ruta: str, **extra) -> dict:
        return {
            "sistema": self.sistema,
            "usuario_origen": self.usuario_origen,
            "id_peticion": self.id_peticion,
            "credencial": self.credencial,
            "ruta": ruta,
            **extra,
        }


class LimitadorVentana:
    """Cuenta peticiones por clave en una ventana deslizante de 60 s (en memoria, un solo proceso)."""

    def __init__(self) -> None:
        self._marcas: dict[str, deque[float]] = {}

    def registrar(self, clave: str, limite: int) -> int | None:
        """Registra una petición. Devuelve None si cabe, o los segundos que hay que esperar."""
        ahora = time.monotonic()
        marcas = self._marcas.setdefault(clave, deque())
        while marcas and ahora - marcas[0] >= SEGUNDOS_VENTANA:
            marcas.popleft()
        if len(marcas) >= limite:
            return max(1, int(SEGUNDOS_VENTANA - (ahora - marcas[0])) + 1)
        marcas.append(ahora)
        return None

    def reiniciar(self) -> None:
        self._marcas.clear()


limitador = LimitadorVentana()
_simultaneas: dict[int, int] = {}
_candado_simultaneas = asyncio.Lock()


def _error_demasiadas(segundos: int) -> ErrorAplicacion:
    return ErrorAplicacion(
        429,
        "DEMASIADAS_PETICIONES",
        "Se superó el límite de peticiones de la integración. Espere e intente de nuevo.",
        {"reintentar_en_segundos": segundos},
        cabeceras={"Retry-After": str(segundos)},
    )


def _ip_permitida(ip: str | None, permitidas: list) -> bool:
    if ip is None:
        return False
    try:
        direccion = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for permitida in permitidas:
        try:
            if direccion in ipaddress.ip_network(str(permitida), strict=False):
                return True
        except ValueError:
            continue
    return False


async def _denegar(
    sesion: AsyncSession,
    request: Request,
    estado_http: int,
    codigo: str,
    mensaje: str,
    *,
    credencial: str | None = None,
    sistema: str | None = None,
    motivo: str,
) -> ErrorAplicacion:
    """Audita el acceso denegado y devuelve el error para lanzarlo."""
    usuario_origen = (request.headers.get("x-usuario-origen") or "")[:60] or None
    await auditoria.registrar_evento(
        sesion,
        auditoria.INTEGRACION_ACCESO_DENEGADO,
        request,
        nombre_usuario=f"{sistema or 'INTEGRACION'}:{usuario_origen or '-'}",
        resultado=codigo,
        detalle={
            "sistema": sistema,
            "credencial": credencial,
            "usuario_origen": usuario_origen,
            "ruta": request.url.path,
            "motivo": motivo,
        },
    )
    return ErrorAplicacion(estado_http, codigo, mensaje)


def _id_peticion(request: Request) -> str:
    """El X-Id-Peticion de Vulcano si es un UUID; si no, uno nuevo. Queda en request.state."""
    recibido = request.headers.get("x-id-peticion", "")
    id_peticion = recibido.lower() if PATRON_ID_PETICION.match(recibido) else str(uuid.uuid4())
    request.state.id_peticion = id_peticion
    return id_peticion


def requerir_integracion(
    alcance: str | None, *, exige_usuario_origen: bool = True, es_busqueda: bool = False
) -> Callable:
    """
    Dependencia de FastAPI que autentica la llave y entrega el ContextoIntegracion.

    alcance=None: cualquier alcance sirve (ruta de salud).
    """

    async def dependencia(
        request: Request, sesion: Annotated[AsyncSession, Depends(obtener_sesion_base_datos)]
    ) -> AsyncIterator[ContextoIntegracion]:
        id_peticion = _id_peticion(request)

        if obtener_configuracion().integracion_exige_https and request.url.scheme != "https":
            raise await _denegar(
                sesion,
                request,
                403,
                "SIN_PERMISO",
                "La integración solo se acepta por HTTPS.",
                motivo="SIN_HTTPS",
            )

        coincidencia = PATRON_BEARER.match(request.headers.get("authorization", ""))
        if coincidencia is None:
            raise await _denegar(
                sesion, request, 401, "NO_AUTENTICADO", MENSAJE_NO_AUTENTICADO, motivo="SIN_LLAVE"
            )
        credencial = (
            await sesion.execute(
                text("""
                    SELECT id, sistema, nombre, alcances, ips_permitidas, ultimo_uso_en,
                           activa AND (vence_en IS NULL OR vence_en > now()) AS vigente,
                           ultimo_uso_en IS NULL
                             OR ultimo_uso_en < now() - make_interval(secs => :segundos) AS registrar_uso
                    FROM esart_ref.credenciales_integracion
                    WHERE huella = :huella
                """),
                {
                    "huella": huella_de_llave(coincidencia.group(1)),
                    "segundos": SEGUNDOS_ENTRE_REGISTROS_DE_USO,
                },
            )
        ).first()
        if credencial is None or not credencial.vigente:
            raise await _denegar(
                sesion,
                request,
                401,
                "NO_AUTENTICADO",
                MENSAJE_NO_AUTENTICADO,
                credencial=credencial.nombre if credencial else None,
                sistema=credencial.sistema if credencial else None,
                motivo="LLAVE_REVOCADA" if credencial else "LLAVE_DESCONOCIDA",
            )

        ip = obtener_ip_cliente(request)
        if not _ip_permitida(ip, credencial.ips_permitidas):
            raise await _denegar(
                sesion,
                request,
                403,
                "SIN_PERMISO",
                MENSAJE_SIN_PERMISO,
                credencial=credencial.nombre,
                sistema=credencial.sistema,
                motivo="IP_NO_PERMITIDA",
            )
        if alcance is not None and alcance not in credencial.alcances:
            raise await _denegar(
                sesion,
                request,
                403,
                "SIN_PERMISO",
                MENSAJE_SIN_PERMISO,
                credencial=credencial.nombre,
                sistema=credencial.sistema,
                motivo=f"SIN_ALCANCE_{alcance}",
            )

        usuario_origen = request.headers.get("x-usuario-origen", "")
        if exige_usuario_origen and not PATRON_USUARIO_ORIGEN.match(usuario_origen):
            raise ErrorAplicacion(
                422,
                "DATOS_INVALIDOS",
                "Falta la cabecera X-Usuario-Origen o tiene un formato inválido.",
                {
                    "campos": [
                        {"campo": "X-Usuario-Origen", "motivo": "De 1 a 60 caracteres A-Z a-z 0-9 . _ @ : -"}
                    ]
                },
            )

        largo = request.headers.get("content-length")
        if largo is not None and largo.isdigit() and int(largo) > BYTES_MAXIMOS_CUERPO:
            raise ErrorAplicacion(
                413,
                "LOTE_DEMASIADO_GRANDE",
                "La petición supera el tamaño máximo de 64 KB.",
                {"bytes_maximos": BYTES_MAXIMOS_CUERPO},
            )

        espera = limitador.registrar(f"todas:{credencial.id}", PETICIONES_POR_MINUTO)
        if espera is None and es_busqueda:
            espera = limitador.registrar(f"busqueda:{credencial.id}", BUSQUEDAS_POR_MINUTO)
        if espera is not None:
            raise _error_demasiadas(espera)

        async with _candado_simultaneas:
            if _simultaneas.get(credencial.id, 0) >= PETICIONES_SIMULTANEAS:
                raise _error_demasiadas(1)
            _simultaneas[credencial.id] = _simultaneas.get(credencial.id, 0) + 1
        try:
            if credencial.registrar_uso:
                await sesion.execute(
                    text(
                        "UPDATE esart_ref.credenciales_integracion SET ultimo_uso_en = now() WHERE id = :id"
                    ),
                    {"id": credencial.id},
                )
                await sesion.commit()
            yield ContextoIntegracion(
                credencial_id=credencial.id,
                credencial=credencial.nombre,
                sistema=credencial.sistema,
                usuario_origen=usuario_origen,
                id_peticion=id_peticion,
                ip=ip,
            )
        finally:
            async with _candado_simultaneas:
                _simultaneas[credencial.id] = max(0, _simultaneas.get(credencial.id, 1) - 1)

    return dependencia
