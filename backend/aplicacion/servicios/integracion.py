"""
API de integración con sistemas externos (Vulcano): habilitación, padrón y disparos.

Contrato: docs/contrato_integracion_vulcano.md. Reglas que cumple este módulo:
- Datos mínimos: cada función devuelve solo los campos de su caso de uso.
- La habilitación se calcula con la MISMA consulta de la pantalla de ESART
  (habilitacion.CONSULTA_ESTADO): nunca dan resultados distintos.
- Sin listar el padrón: solo cédula exacta (individual o por lote) y una búsqueda de 10 resultados.
- Auditoría: un evento por cédula, con el usuario del sistema externo (ContextoIntegracion).
"""

import re
import unicodedata
from datetime import UTC, date, datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from aplicacion.nucleo.errores import ErrorAplicacion
from aplicacion.seguridad.integracion import ContextoIntegracion
from aplicacion.servicios import auditoria, habilitacion

MAXIMO_CEDULAS_POR_LOTE = 500
MAXIMO_RESULTADOS_BUSQUEDA = 10
MINIMO_LETRAS_PALABRA = 3
# Colombia no tiene horario de verano: la fecha de "hoy" es UTC-5.
ZONA_COLOMBIA = timezone(timedelta(hours=-5))

RESULTADO_NO_ENCONTRADO = "NO_ENCONTRADO"


def instante(momento: datetime) -> str:
    """Instante en UTC con el formato del contrato: AAAA-MM-DDTHH:MM:SSZ."""
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def ahora_utc() -> str:
    return instante(datetime.now(UTC))


def hoy_colombia() -> date:
    return datetime.now(ZONA_COLOMBIA).date()


def normalizar_lote(cedulas: list[str], campo: str = "cedulas") -> list[str]:
    """
    Normaliza un lote de cédulas, conserva el orden y quita repetidas.
    Más de 500 → 413; alguna mal formada → 422 con todas las posiciones inválidas.
    """
    if len(cedulas) > MAXIMO_CEDULAS_POR_LOTE:
        raise ErrorAplicacion(
            413,
            "LOTE_DEMASIADO_GRANDE",
            f"El lote tiene {len(cedulas)} cédulas; el máximo es {MAXIMO_CEDULAS_POR_LOTE}.",
            {"maximo": MAXIMO_CEDULAS_POR_LOTE},
        )
    normalizadas, errores = [], []
    for posicion, cedula in enumerate(cedulas):
        limpia = habilitacion.CARACTERES_A_QUITAR_DE_CEDULA.sub("", cedula or "")
        if not habilitacion.PATRON_CEDULA.match(limpia):
            errores.append(
                {"campo": f"{campo}.{posicion}", "motivo": "La cédula debe tener de 5 a 15 dígitos."}
            )
        elif limpia not in normalizadas:
            normalizadas.append(limpia)
    if errores:
        raise ErrorAplicacion(
            422, "DATOS_INVALIDOS", "Hay cédulas con formato inválido.", {"campos": errores}
        )
    return normalizadas


def normalizar_una(cedula: str, campo: str) -> str:
    """Normaliza una cédula suelta; 422 con el nombre del campo si está mal formada."""
    limpia = habilitacion.CARACTERES_A_QUITAR_DE_CEDULA.sub("", cedula or "")
    if not habilitacion.PATRON_CEDULA.match(limpia):
        raise ErrorAplicacion(
            422,
            "DATOS_INVALIDOS",
            "La cédula debe tener de 5 a 15 dígitos.",
            {"campos": [{"campo": campo, "motivo": "La cédula debe tener de 5 a 15 dígitos."}]},
        )
    return limpia


async def _auditar(
    sesion: AsyncSession,
    request: Request,
    contexto: ContextoIntegracion,
    accion: str,
    ruta: str,
    eventos: list[tuple[str | None, str, dict]],
) -> None:
    """Un evento por elemento (cédula, resultado, detalle extra) y un solo commit al final."""
    for documento, resultado, extra in eventos:
        await auditoria.registrar_evento(
            sesion,
            accion,
            request,
            nombre_usuario=contexto.nombre_auditoria,
            documento=documento,
            resultado=resultado,
            detalle=contexto.detalle_auditoria(ruta, **extra),
            confirmar=False,
        )
    await sesion.commit()


# --- Habilitación (§4) -------------------------------------------------------------------


def resultado_habilitacion(fila, parametros: habilitacion.ParametrosHabilitacion) -> dict:
    """Campos comunes del contrato §4: resultado, motivos, reentrenamiento y habilitacion_vence."""
    criterios = habilitacion.construir_criterios(fila, parametros)
    estado = habilitacion.estado_reentrenamiento(fila)
    reentrenamiento = (
        None
        if estado == habilitacion.ESTADO_REENTRENAMIENTO_SIN_REGISTRO
        else {"vence": fila.reentrenamiento_vence.isoformat(), "estado": estado}
    )
    # El APTO "vence" solo si se sostiene únicamente por el reentrenamiento.
    habilitacion_vence = None
    if fila.resultado == habilitacion.RESULTADO_APTO and fila.fecha_curso is None:
        habilitacion_vence = fila.reentrenamiento_vence.isoformat()
    return {
        "resultado": fila.resultado,
        "motivos": habilitacion.motivos_no_apto(criterios),
        "reentrenamiento": reentrenamiento,
        "habilitacion_vence": habilitacion_vence,
    }


async def _estado_por_cedula(sesion: AsyncSession, cedulas: list[str]):
    """Estado de habilitación de las cédulas pedidas, con la consulta única de la regla."""
    parametros = await habilitacion.cargar_parametros(sesion)
    filas = (
        await sesion.execute(
            # SQL solo de constantes; las cédulas van como parámetro enlazado.
            text(
                habilitacion.CONSULTA_ESTADO  # noqa: S608
                + "SELECT * FROM estado WHERE documento_identidad = ANY(CAST(:cedulas AS text[]))"
            ),
            {**habilitacion._parametros_sql(parametros), "cedulas": cedulas},  # noqa: SLF001
        )
    ).all()
    return {fila.documento_identidad: fila for fila in filas}, parametros


async def verificar_individual(
    sesion: AsyncSession, request: Request, contexto: ContextoIntegracion, cedula: str
) -> dict:
    """§4.1: una cédula, con nombre y grado. 404 si no está en el padrón (y queda auditado)."""
    cedula = normalizar_una(cedula, "cedula")
    evaluado_en = ahora_utc()
    filas, parametros = await _estado_por_cedula(sesion, [cedula])
    fila = filas.get(cedula)
    ruta = "habilitacion/verificar"
    if fila is None:
        await _auditar(
            sesion,
            request,
            contexto,
            auditoria.INTEGRACION_VERIFICACION,
            ruta,
            [(cedula, RESULTADO_NO_ENCONTRADO, {})],
        )
        raise ErrorAplicacion(404, "ARTILLERO_NO_ENCONTRADO", "No se encontró un militar con esa cédula.")
    await _auditar(
        sesion, request, contexto, auditoria.INTEGRACION_VERIFICACION, ruta, [(cedula, fila.resultado, {})]
    )
    return {
        "nombre_completo": habilitacion.nombre_completo(fila),
        "grado": fila.grado,
        **resultado_habilitacion(fila, parametros),
        "evaluado_en": evaluado_en,
    }


async def verificar_lote(
    sesion: AsyncSession, request: Request, contexto: ContextoIntegracion, cedulas: list[str]
) -> dict:
    """§4.2: hasta 500 cédulas, sin identidad, en el mismo orden en que llegaron."""
    cedulas = normalizar_lote(cedulas)
    evaluado_en = ahora_utc()
    filas, parametros = await _estado_por_cedula(sesion, cedulas)
    resultados, eventos = [], []
    for posicion, cedula in enumerate(cedulas):
        fila = filas.get(cedula)
        if fila is None:
            resultados.append({"cedula": cedula, "encontrado": False})
            eventos.append((cedula, RESULTADO_NO_ENCONTRADO, {"posicion_en_lote": posicion}))
        else:
            resultados.append(
                {"cedula": cedula, "encontrado": True, **resultado_habilitacion(fila, parametros)}
            )
            eventos.append((cedula, fila.resultado, {"posicion_en_lote": posicion}))
    await _auditar(
        sesion, request, contexto, auditoria.INTEGRACION_VERIFICACION, "habilitacion/lote", eventos
    )
    return {"evaluado_en": evaluado_en, "resultados": resultados}


# --- Padrón (§5 y §6) --------------------------------------------------------------------


def _sin_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


# Misma normalización en SQL que _sin_tildes (minúsculas y sin tildes ni diéresis).
NOMBRE_NORMALIZADO_SQL = (
    "translate(lower(p.nombres || ' ' || p.apellidos), 'áéíóúüñàèìòùÁÉÍÓÚÜÑ', 'aeiouunaeiouaeiouun')"
)


def interpretar_busqueda(texto: str) -> tuple[str, str | list[str]]:
    """
    ("CEDULA", cédula) si el texto es solo dígitos; ("NOMBRE", palabras) si no.
    Las palabras quedan sin tildes, en minúsculas y solo con letras (seguras para la expresión regular).
    """
    limpio = (texto or "").strip()
    sin_separadores = habilitacion.CARACTERES_A_QUITAR_DE_CEDULA.sub("", limpio)
    if sin_separadores.isdigit():
        return "CEDULA", normalizar_una(sin_separadores, "texto")
    palabras = re.findall(r"[a-z]+", _sin_tildes(limpio))
    if not 3 <= len(limpio) <= 60 or not palabras or any(len(p) < MINIMO_LETRAS_PALABRA for p in palabras):
        raise ErrorAplicacion(
            422,
            "DATOS_INVALIDOS",
            "Escriba una cédula completa o al menos 3 letras de cada palabra del nombre o apellido.",
            {
                "campos": [
                    {"campo": "texto", "motivo": "De 3 a 60 caracteres; cada palabra con 3 letras o más."}
                ]
            },
        )
    return "NOMBRE", palabras


def _unidad(fila) -> dict | None:
    if fila.unidad_sigla is None:
        return None
    return {"sigla": fila.unidad_sigla, "nombre": fila.unidad_nombre}


CONSULTA_PADRON = """
    SELECT p.documento_identidad, p.nombres, p.apellidos, p.grado, p.activo,
           u.codigo AS unidad_sigla, u.nombre AS unidad_nombre
    FROM esart.personal_militar p
    LEFT JOIN esart_ref.unidades_militares u ON u.id = p.unidad_actual_id
"""


async def buscar_padron(
    sesion: AsyncSession, request: Request, contexto: ContextoIntegracion, texto: str
) -> dict:
    """§5: cédula exacta o nombre/apellido por comienzo de palabra; máximo 10 resultados."""
    tipo, valor = interpretar_busqueda(texto)
    if tipo == "CEDULA":
        condicion, parametros = "p.documento_identidad = :cedula", {"cedula": valor}
    else:
        # Cada palabra debe aparecer al comienzo de alguna palabra del nombre completo.
        condicion = " AND ".join(
            f"{NOMBRE_NORMALIZADO_SQL} ~ ('(^| )' || :palabra_{i})" for i in range(len(valor))
        )
        parametros = {f"palabra_{i}": palabra for i, palabra in enumerate(valor)}
    filas = (
        await sesion.execute(
            # Condiciones fijas de este archivo; los valores van como parámetros enlazados.
            text(
                CONSULTA_PADRON  # noqa: S608
                + " WHERE "
                + condicion
                + " ORDER BY p.apellidos, p.nombres, p.id LIMIT :limite"
            ),
            {**parametros, "limite": MAXIMO_RESULTADOS_BUSQUEDA + 1},
        )
    ).all()
    truncado = len(filas) > MAXIMO_RESULTADOS_BUSQUEDA
    filas = filas[:MAXIMO_RESULTADOS_BUSQUEDA]
    resultados = [
        {
            "cedula": fila.documento_identidad,
            "nombre_completo": habilitacion.nombre_completo(fila),
            "grado": fila.grado,
            "unidad": _unidad(fila),
            "activo": fila.activo,
        }
        for fila in filas
    ]
    extra = {"texto_buscado": texto.strip()[:60], "resultados": len(resultados), "truncado": truncado}
    eventos = [(r["cedula"], "ENCONTRADO", extra) for r in resultados] or [(None, "SIN_RESULTADOS", extra)]
    await _auditar(sesion, request, contexto, auditoria.INTEGRACION_BUSQUEDA_PADRON, "padron/buscar", eventos)
    return {"resultados": resultados, "truncado": truncado}


async def revisar_padron(
    sesion: AsyncSession, request: Request, contexto: ContextoIntegracion, cedulas: list[str]
) -> dict:
    """§6: si cada cédula sigue en el padrón y activa, con grado y unidad (sin nombre)."""
    cedulas = normalizar_lote(cedulas)
    revisado_en = ahora_utc()
    filas = {
        fila.documento_identidad: fila
        for fila in (
            await sesion.execute(
                text(CONSULTA_PADRON + " WHERE p.documento_identidad = ANY(CAST(:cedulas AS text[]))"),  # noqa: S608
                {"cedulas": cedulas},
            )
        ).all()
    }
    resultados, eventos = [], []
    for posicion, cedula in enumerate(cedulas):
        fila = filas.get(cedula)
        if fila is None:
            resultados.append({"cedula": cedula, "encontrado": False})
            eventos.append((cedula, RESULTADO_NO_ENCONTRADO, {"posicion_en_lote": posicion}))
            continue
        resultados.append(
            {
                "cedula": cedula,
                "encontrado": True,
                "activo": fila.activo,
                "grado": fila.grado,
                "unidad": _unidad(fila),
            }
        )
        eventos.append((cedula, "ACTIVO" if fila.activo else "INACTIVO", {"posicion_en_lote": posicion}))
    await _auditar(
        sesion, request, contexto, auditoria.INTEGRACION_REVISION_PADRON, "padron/revisar", eventos
    )
    return {"revisado_en": revisado_en, "resultados": resultados}


# --- Disparos atribuidos (§7) ------------------------------------------------------------

ESTADO_VIGENTE = "VIGENTE"
ESTADO_ANULADO = "ANULADO"
FECHA_MINIMA_DISPARO = date(2000, 1, 1)

# Campos del registro que se comparan para decidir si un reenvío trae los mismos datos.
CAMPOS_DISPARO = (
    "cedula_comandante",
    "sistema_tipo",
    "sistema_modelo",
    "sistema_calibre",
    "sistema_numero_serie",
    "fecha",
    "cantidad",
    "naturaleza",
    "unidad_sigla",
    "unidad_nombre",
)

CONSULTA_DISPARO = """
    SELECT d.id, d.id_registro, d.version, d.estado, d.motivo_anulacion, d.recibido_en, d.actualizado_en,
           d.sistema_tipo, d.sistema_modelo, d.sistema_calibre, d.sistema_numero_serie, d.fecha,
           d.cantidad, d.naturaleza, d.unidad_sigla, d.unidad_nombre, d.unidad_militar_id,
           p.documento_identidad AS cedula_comandante
    FROM esart.disparos_atribuidos d
    JOIN esart.personal_militar p ON p.id = d.personal_id
    WHERE d.sistema_origen = :sistema AND d.id_registro = :id_registro
"""


def datos_disparo(cuerpo) -> dict:
    """Aplana el cuerpo validado de §7.1 en los campos de la tabla."""
    return {
        "cedula_comandante": cuerpo.cedula_comandante,
        "sistema_tipo": cuerpo.sistema.tipo,
        "sistema_modelo": cuerpo.sistema.modelo,
        "sistema_calibre": cuerpo.sistema.calibre,
        "sistema_numero_serie": cuerpo.sistema.numero_serie,
        "fecha": cuerpo.fecha,
        "cantidad": cuerpo.cantidad,
        "naturaleza": cuerpo.naturaleza,
        "unidad_sigla": cuerpo.unidad.sigla,
        "unidad_nombre": cuerpo.unidad.nombre,
    }


def _comparable(datos: dict) -> dict:
    return {campo: (v.isoformat() if isinstance(v := datos[campo], date) else v) for campo in CAMPOS_DISPARO}


def respuesta_disparo(fila, completa: bool = False) -> dict:
    respuesta = {
        "id_registro": fila.id_registro,
        "version": fila.version,
        "estado": fila.estado,
        "unidad_conciliada": fila.unidad_militar_id is not None,
        "recibido_en": instante(fila.recibido_en),
        "actualizado_en": instante(fila.actualizado_en),
    }
    if completa:
        respuesta.update(
            {
                "cedula_comandante": fila.cedula_comandante,
                "sistema": {
                    "tipo": fila.sistema_tipo,
                    "modelo": fila.sistema_modelo,
                    "calibre": fila.sistema_calibre,
                    "numero_serie": fila.sistema_numero_serie,
                },
                "fecha": fila.fecha.isoformat(),
                "cantidad": fila.cantidad,
                "naturaleza": fila.naturaleza,
                "unidad": {"sigla": fila.unidad_sigla, "nombre": fila.unidad_nombre},
                "motivo_anulacion": fila.motivo_anulacion,
            }
        )
    return respuesta


def _error_version(codigo: str, mensaje: str, version_actual: int) -> ErrorAplicacion:
    return ErrorAplicacion(409, codigo, mensaje, {"version_actual": version_actual})


async def _rechazar(
    sesion: AsyncSession,
    request: Request,
    contexto: ContextoIntegracion,
    ruta: str,
    cedula: str,
    base_auditoria: dict,
    error: ErrorAplicacion,
) -> ErrorAplicacion:
    """Deshace lo pendiente, audita el rechazo (RECHAZADO con su código) y devuelve el error para lanzarlo."""
    await sesion.rollback()
    await _auditar(
        sesion,
        request,
        contexto,
        auditoria.INTEGRACION_DISPAROS,
        ruta,
        [(cedula, "RECHAZADO", {**base_auditoria, "motivo": error.codigo})],
    )
    return error


async def _leer_disparo(sesion: AsyncSession, sistema: str, id_registro: str, bloquear: bool = False):
    consulta = CONSULTA_DISPARO + (" FOR UPDATE OF d" if bloquear else "")
    return (await sesion.execute(text(consulta), {"sistema": sistema, "id_registro": id_registro})).first()


async def _personal_id(sesion: AsyncSession, cedula: str) -> int:
    personal_id = await sesion.scalar(
        text("SELECT id FROM esart.personal_militar WHERE documento_identidad = :cedula"), {"cedula": cedula}
    )
    if personal_id is None:
        raise ErrorAplicacion(404, "ARTILLERO_NO_ENCONTRADO", "No se encontró un militar con esa cédula.")
    return personal_id


async def _unidad_conciliada(sesion: AsyncSession, sigla: str, nombre: str) -> int | None:
    """Unidad de ESART que corresponde a la sigla o, si no, al nombre que envía el sistema externo."""
    return await sesion.scalar(
        text("""
            SELECT id FROM esart_ref.unidades_militares
            WHERE upper(codigo) = upper(:sigla) OR lower(nombre) = lower(:nombre)
            ORDER BY (upper(codigo) = upper(:sigla)) DESC, id
            LIMIT 1
        """),
        {"sigla": sigla.strip(), "nombre": nombre.strip()},
    )


async def entregar_disparo(
    sesion: AsyncSession, request: Request, contexto: ContextoIntegracion, id_registro: str, cuerpo
) -> tuple[int, dict]:
    """
    §7.1: crea (201), reconoce un reenvío (200 sin cambios) o corrige (200) un registro.
    Devuelve (estado_http, cuerpo).
    """
    datos = datos_disparo(cuerpo)
    if cuerpo.fecha > hoy_colombia() or cuerpo.fecha < FECHA_MINIMA_DISPARO:
        raise ErrorAplicacion(
            422,
            "DATOS_INVALIDOS",
            "La fecha del disparo no puede ser futura ni anterior al año 2000.",
            {"campos": [{"campo": "fecha", "motivo": "Fecha fuera de rango"}]},
        )
    ruta = "disparos"
    base_auditoria = {"id_registro": id_registro, "version": cuerpo.version}
    try:
        personal_id = await _personal_id(sesion, cuerpo.cedula_comandante)
    except ErrorAplicacion:
        await _auditar(
            sesion,
            request,
            contexto,
            auditoria.INTEGRACION_DISPAROS,
            ruta,
            [(cuerpo.cedula_comandante, "RECHAZADO", {**base_auditoria, "motivo": "NO_ENCONTRADO"})],
        )
        raise
    unidad_id = await _unidad_conciliada(sesion, cuerpo.unidad.sigla, cuerpo.unidad.nombre)
    valores = {
        **{campo: valor for campo, valor in datos.items() if campo != "cedula_comandante"},
        "sistema": contexto.sistema,
        "id_registro": id_registro,
        "personal_id": personal_id,
        "unidad_militar_id": unidad_id,
        "version": cuerpo.version,
    }
    creado = await sesion.scalar(
        text("""
            INSERT INTO esart.disparos_atribuidos (
                sistema_origen, id_registro, personal_id, sistema_tipo, sistema_modelo, sistema_calibre,
                sistema_numero_serie, fecha, cantidad, naturaleza, unidad_sigla, unidad_nombre,
                unidad_militar_id, version)
            VALUES (:sistema, :id_registro, :personal_id, :sistema_tipo, :sistema_modelo, :sistema_calibre,
                    :sistema_numero_serie, :fecha, :cantidad, :naturaleza, :unidad_sigla, :unidad_nombre,
                    :unidad_militar_id, :version)
            ON CONFLICT (sistema_origen, id_registro) DO NOTHING
            RETURNING id
        """),
        valores,
    )
    if creado is not None:
        await _auditar(
            sesion,
            request,
            contexto,
            auditoria.INTEGRACION_DISPAROS,
            ruta,
            [(cuerpo.cedula_comandante, "RECIBIDO", base_auditoria)],
        )
        return 201, respuesta_disparo(await _leer_disparo(sesion, contexto.sistema, id_registro))

    actual = await _leer_disparo(sesion, contexto.sistema, id_registro, bloquear=True)
    cedula = cuerpo.cedula_comandante
    if actual.estado == ESTADO_ANULADO:
        raise await _rechazar(
            sesion,
            request,
            contexto,
            ruta,
            cedula,
            base_auditoria,
            _error_version(
                "REGISTRO_ANULADO", "El registro fue anulado; envíe un registro nuevo.", actual.version
            ),
        )
    if cuerpo.version < actual.version:
        raise await _rechazar(
            sesion,
            request,
            contexto,
            ruta,
            cedula,
            base_auditoria,
            _error_version(
                "VERSION_DESACTUALIZADA",
                "ESART ya tiene una versión más reciente de este registro.",
                actual.version,
            ),
        )
    antes = _comparable(actual._mapping)  # noqa: SLF001
    despues = _comparable(datos)
    if cuerpo.version == actual.version:
        if antes != despues:
            raise await _rechazar(
                sesion,
                request,
                contexto,
                ruta,
                cedula,
                base_auditoria,
                _error_version(
                    "CONFLICTO_DE_VERSION",
                    "Misma versión con datos distintos: suba la versión para corregir.",
                    actual.version,
                ),
            )
        await sesion.rollback()
        await _auditar(
            sesion,
            request,
            contexto,
            auditoria.INTEGRACION_DISPAROS,
            ruta,
            [(cuerpo.cedula_comandante, "SIN_CAMBIOS", base_auditoria)],
        )
        return 200, respuesta_disparo(actual)

    await sesion.execute(
        text("""
            UPDATE esart.disparos_atribuidos
            SET personal_id = :personal_id, sistema_tipo = :sistema_tipo, sistema_modelo = :sistema_modelo,
                sistema_calibre = :sistema_calibre, sistema_numero_serie = :sistema_numero_serie,
                fecha = :fecha, cantidad = :cantidad, naturaleza = :naturaleza,
                unidad_sigla = :unidad_sigla, unidad_nombre = :unidad_nombre,
                unidad_militar_id = :unidad_militar_id, version = :version, actualizado_en = now()
            WHERE sistema_origen = :sistema AND id_registro = :id_registro
        """),
        valores,
    )
    cambios = {
        campo: {"antes": antes[campo], "despues": despues[campo]}
        for campo in antes
        if antes[campo] != despues[campo]
    }
    await _auditar(
        sesion,
        request,
        contexto,
        auditoria.INTEGRACION_DISPAROS,
        ruta,
        [
            (
                cuerpo.cedula_comandante,
                "CORREGIDO",
                {**base_auditoria, "version_anterior": actual.version, "cambios": cambios},
            )
        ],
    )
    return 200, respuesta_disparo(await _leer_disparo(sesion, contexto.sistema, id_registro))


async def anular_disparo(
    sesion: AsyncSession,
    request: Request,
    contexto: ContextoIntegracion,
    id_registro: str,
    version: int,
    motivo: str,
) -> dict:
    """§7.2: anula el registro (no se borra). Repetir la misma anulación responde igual, sin cambios."""
    actual = await _leer_disparo(sesion, contexto.sistema, id_registro, bloquear=True)
    if actual is None:
        await sesion.rollback()
        raise ErrorAplicacion(
            404, "RECURSO_NO_ENCONTRADO", "No existe un registro de disparos con ese identificador."
        )
    base_auditoria = {"id_registro": id_registro, "version": version}
    ruta = "disparos/anular"
    if actual.estado == ESTADO_ANULADO:
        if version == actual.version:
            await sesion.rollback()
            await _auditar(
                sesion,
                request,
                contexto,
                auditoria.INTEGRACION_DISPAROS,
                ruta,
                [(actual.cedula_comandante, "SIN_CAMBIOS", base_auditoria)],
            )
            return respuesta_disparo(actual)
        raise await _rechazar(
            sesion,
            request,
            contexto,
            ruta,
            actual.cedula_comandante,
            base_auditoria,
            _error_version("REGISTRO_ANULADO", "El registro ya estaba anulado.", actual.version),
        )
    if version <= actual.version:
        raise await _rechazar(
            sesion,
            request,
            contexto,
            ruta,
            actual.cedula_comandante,
            base_auditoria,
            _error_version(
                "VERSION_DESACTUALIZADA",
                "La anulación debe llevar una versión mayor que la guardada.",
                actual.version,
            ),
        )
    await sesion.execute(
        text("""
            UPDATE esart.disparos_atribuidos
            SET estado = 'ANULADO', motivo_anulacion = :motivo, version = :version, actualizado_en = now()
            WHERE sistema_origen = :sistema AND id_registro = :id_registro
        """),
        {"motivo": motivo, "version": version, "sistema": contexto.sistema, "id_registro": id_registro},
    )
    await _auditar(
        sesion,
        request,
        contexto,
        auditoria.INTEGRACION_DISPAROS,
        ruta,
        [(actual.cedula_comandante, "ANULADO", {**base_auditoria, "motivo": motivo})],
    )
    return respuesta_disparo(await _leer_disparo(sesion, contexto.sistema, id_registro))


async def consultar_disparo(sesion: AsyncSession, contexto: ContextoIntegracion, id_registro: str) -> dict:
    """§7.3: el registro guardado, solo si es del mismo sistema."""
    fila = await _leer_disparo(sesion, contexto.sistema, id_registro)
    if fila is None:
        raise ErrorAplicacion(
            404, "RECURSO_NO_ENCONTRADO", "No existe un registro de disparos con ese identificador."
        )
    return respuesta_disparo(fila, completa=True)
