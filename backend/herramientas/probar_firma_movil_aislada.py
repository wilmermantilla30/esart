"""
Prueba de punta a punta de la firma desde el celular en un PostgreSQL efímero (nunca toca esart_db).

Reutiliza el laboratorio de p0018 (copia en p0014 + esquema heredado + Alembic con sus guardas) y
migra hasta head (p0019). Luego, como esart_aplicacion y con los servicios reales:
  solicitar firma (borrador v1 + QR) → abrir desde el "celular" → descargar borrador →
  firmar con rúbrica + TOTP real → PDF final v2 con la rúbrica, evidencias y auditoría encadenada.
Y los casos de rechazo: TOTP inválido, token reutilizado, enlace vencido, rúbrica vacía, firmante
sin autenticador, firmante sin autorización, sin aceptar la declaración.

Uso desde backend/:  .venv\\Scripts\\python.exe herramientas\\probar_firma_movil_aislada.py
"""

# ruff: noqa: E501, S608

import asyncio
import base64
import io
import json
import os
import secrets
import sys
import tempfile
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
CARPETA_DOCUMENTOS = Path(tempfile.mkdtemp(prefix="esart-firma-docs-")).resolve()
# Configuración solo de este proceso (no se escribe en .env): TOTP con clave efímera y almacén temporal.
os.environ.update(
    TOTP_HABILITADO="true",
    TOTP_CLAVE_CIFRADO=base64.b64encode(secrets.token_bytes(32)).decode(),
    DOCUMENTOS_PERSISTENCIA_HABILITADA="true",
    DIRECTORIO_DOCUMENTOS_PRIVADOS=str(CARPETA_DOCUMENTOS),
)

import pyotp  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from herramientas.probar_p0018_aislada import (  # noqa: E402
    RESULTADOS,
    Laboratorio,
    comprobar,
    crear_base,
    instalar_heredado,
)

# Quién lee la base para verificar: el dueño de las tablas nuevas (esart_migrador si se migró con
# Alembic; el superusuario si se aplicó el SQL manual como postgres).
USUARIO_VERIFICACION = "esart_migrador"


class Peticion:
    """Lo mínimo de fastapi.Request que usan los servicios (IP y agente de usuario)."""

    def __init__(self):
        self.headers = {"user-agent": "Celular de laboratorio"}
        self.client = type("Cliente", (), {"host": "127.0.0.1"})()


def rubrica(vacia: bool = False) -> str:
    imagen = Image.new("RGBA", (600, 220), (0, 0, 0, 0))
    if not vacia:
        ImageDraw.Draw(imagen).line(
            [(40, 160), (140, 50), (240, 170), (340, 60), (440, 150), (560, 90)],
            fill=(15, 30, 90, 255),
            width=7,
        )
    salida = io.BytesIO()
    imagen.save(salida, "PNG")
    return "data:image/png;base64," + base64.b64encode(salida.getvalue()).decode()


async def preparar_datos(lab: Laboratorio) -> dict:
    """Usuarios, militar y TOTP del firmante (como migrador, dueño de la copia)."""
    from aplicacion.servicios.totp import TotpService

    con = await lab.conectar("esart_migrador")
    try:
        # Permisos que la API ya tiene en esart_db sobre esart/esart_ref/seguridad (fuera de esart_firma,
        # que es lo que se prueba: ahí solo valen los GRANT de p0018 y p0019).
        for esquema in ("esart", "esart_ref", "seguridad"):
            await con.execute(f"GRANT USAGE ON SCHEMA {esquema} TO esart_aplicacion")
            await con.execute(
                f"GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA {esquema} TO esart_aplicacion"
            )
            await con.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {esquema} TO esart_aplicacion")
        await con.execute(
            "INSERT INTO esart.personal_militar (documento_identidad, nombres, apellidos, grado, genero, categoria) VALUES ('1024589632','Carlos Andrés','Colorado Gil','SV','M','SUBOFICIAL'), ('80111222','Juan','Pérez Gómez','CR','M','OFICIAL')"
        )
        ids = {}
        for nombre, documento in (
            ("generador", None),
            ("director", "80111222"),
            ("sin_totp", None),
            ("admin", None),
        ):
            ids[nombre] = await con.fetchval(
                "INSERT INTO esart_ref.usuarios (usuario, documento_identidad) VALUES ($1, $2) RETURNING id",
                nombre,
                documento,
            )
        secreto = pyotp.random_base32()
        await con.execute(
            "INSERT INTO seguridad.usuario_totp (usuario_id, secreto_cifrado, estado, activado_en) VALUES ($1, $2, 'ACTIVO', now())",
            ids["director"],
            TotpService.cifrar(ids["director"], secreto),
        )
        return {**ids, "secreto": secreto}
    finally:
        await con.close()


async def flujo(lab: Laboratorio) -> None:
    from types import SimpleNamespace
    from unittest.mock import patch

    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from aplicacion.base_datos.sesion import obtener_sesion_base_datos
    from aplicacion.nucleo.errores import ErrorAplicacion, registrar_manejadores_errores
    from aplicacion.rutas import firma
    from aplicacion.rutas.verificacion import armar_datos_documento
    from aplicacion.seguridad.sesion_http import (
        NOMBRE_CABECERA_CSRF,
        NOMBRE_COOKIE_CSRF,
        obtener_usuario_actual,
    )
    from aplicacion.servicios import firma_movil
    from aplicacion.servicios.almacenamiento_documental import hash_evento_firma

    datos_lab = await preparar_datos(lab)
    motor = create_async_engine(lab.url("esart_aplicacion"), connect_args={"ssl": False})
    peticion = Peticion()

    async def esperar_error(codigo: str, corrutina) -> bool:
        try:
            await corrutina
        except ErrorAplicacion as error:
            if error.codigo != codigo:
                print(f"   esperado {codigo}, recibido {error.codigo}: {error.mensaje}")
            return error.codigo == codigo
        print(f"   esperado {codigo}, no hubo error")
        return False

    try:
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            # El administrador autoriza al Director para ambos tipos; al usuario sin TOTP solo certificación.
            for tipo in firma_movil.TIPOS_FIRMABLES:
                await firma_movil.autorizar_firmante(
                    sesion,
                    usuario_id=datos_lab["director"],
                    tipo=tipo,
                    cargo="Director de la Escuela de Artillería",
                    grado=None,
                    concedido_por=datos_lab["admin"],
                    request=peticion,
                )
            await firma_movil.autorizar_firmante(
                sesion,
                usuario_id=datos_lab["sin_totp"],
                tipo="CERTIFICACION",
                cargo="Subdirector",
                grado="TC",
                concedido_por=datos_lab["admin"],
                request=peticion,
            )
            await sesion.commit()
            candidatos = {c["usuario_id"]: c for c in await firma_movil.listar_candidatos(sesion)}
            comprobar(
                "Candidatos a firmante con nombre y estado del autenticador",
                candidatos[datos_lab["director"]]["totp_activo"] is True
                and candidatos[datos_lab["director"]]["nombre"] == "CR Juan Pérez Gómez"
                and candidatos[datos_lab["sin_totp"]]["totp_activo"] is False,
            )
            firmantes = await firma_movil.listar_firmantes(sesion, "CERTIFICACION")
            director = next(f for f in firmantes if f["usuario_id"] == datos_lab["director"])
            sin_totp = next(f for f in firmantes if f["usuario_id"] == datos_lab["sin_totp"])
            comprobar(
                "Firmantes vigentes con nombre desde personal militar",
                director["nombre"] == "CR Juan Pérez Gómez" and len(firmantes) == 2,
            )
            comprobar(
                "Autorización repetida rechazada",
                await esperar_error(
                    "AUTORIZACION_EXISTENTE",
                    firma_movil.autorizar_firmante(
                        sesion,
                        usuario_id=datos_lab["director"],
                        tipo="CERTIFICACION",
                        cargo="Director",
                        grado=None,
                        concedido_por=datos_lab["admin"],
                        request=peticion,
                    ),
                ),
            )
            await sesion.rollback()

            async def solicitar(tipo, autorizacion):
                fila, datos = await armar_datos_documento(
                    sesion, "1024589632", datos_lab["generador"], "generador"
                )
                respuesta, _ = await firma_movil.solicitar_firma(
                    sesion,
                    datos=datos,
                    tipo=tipo,
                    personal_id=fila.id,
                    autorizacion_id=autorizacion,
                    usuario_id=datos_lab["generador"],
                    directorio=CARPETA_DOCUMENTOS,
                    request=peticion,
                )
                await sesion.commit()
                return respuesta

            comprobar(
                "Firmante sin autenticador no recibe solicitudes",
                await esperar_error(
                    "FIRMANTE_SIN_AUTENTICADOR", solicitar("CERTIFICACION", sin_totp["autorizacion_id"])
                ),
            )
            await sesion.rollback()
            oficio_director = next(
                f
                for f in await firma_movil.listar_firmantes(sesion, "OFICIO_REMISORIO")
                if f["usuario_id"] == datos_lab["director"]
            )
            comprobar(
                "Autorización de otro tipo no sirve",
                await esperar_error(
                    "FIRMANTE_NO_AUTORIZADO", solicitar("CERTIFICACION", oficio_director["autorizacion_id"])
                ),
            )
            await sesion.rollback()

            # --- Solicitud de certificación y "celular" ---
            solicitud = await solicitar("CERTIFICACION", director["autorizacion_id"])
            token = solicitud["token"]
            comprobar(
                "Token del QR de 256 bits (solo se guarda su hash)",
                len(token) >= 43
                and not await sesion.scalar(
                    __import__("sqlalchemy").text(
                        "SELECT 1 FROM esart_firma.solicitudes_firma WHERE token_qr_hash = :t"
                    ),
                    {"t": token},
                ),
            )
            codigo_malo = "000000" if pyotp.TOTP(datos_lab["secreto"]).now() != "000000" else "111111"
            from aplicacion.servicios.ubicacion_firma import UbicacionFirma, verificar_confirmacion

            resumen = await firma_movil.abrir_solicitud(sesion, token)
            await sesion.commit()
            comprobar(
                "El QR abre la solicitud del firmante",
                resumen["estado"] == "ABIERTA" and "Carlos" in resumen["artillero"],
            )
            borrador, _ = await firma_movil.pdf_borrador(sesion, token, CARPETA_DOCUMENTOS)
            comprobar("El QR permite revisar el borrador", borrador.startswith(b"%PDF-"))
            comprobar(
                "Una rúbrica vacía se rechaza",
                await esperar_error(
                    "RUBRICA_VACIA",
                    firma_movil.recibir_rubrica(sesion, token, rubrica(vacia=True), CARPETA_DOCUMENTOS),
                ),
            )
            await sesion.rollback()

            id_sesion = uuid.uuid4()
            fila = await firma_movil.solicitud_web(sesion, solicitud["solicitud_id"], datos_lab["director"])
            ubicacion = UbicacionFirma(pagina=1, x=0.25, y=0.65, ancho=0.3, alto=0.08)
            comprobar(
                "La solicitud comienza sin rúbrica",
                firma_movil.rubrica_recibida(fila, CARPETA_DOCUMENTOS) is None,
            )
            api = FastAPI()
            registrar_manejadores_errores(api)
            api.include_router(firma.enrutador_firma, prefix="/api")
            api.include_router(firma.enrutador_firma_movil, prefix="/api")
            api.dependency_overrides[obtener_sesion_base_datos] = lambda: sesion
            api.dependency_overrides[firma.puede_verificar] = lambda: datos_lab["generador"]
            api.dependency_overrides[obtener_usuario_actual] = lambda: SimpleNamespace(
                id=datos_lab["director"], sesion_id=id_sesion
            )
            ruta = f"/api/firma/solicitudes/{solicitud['solicitud_id']}"
            configuracion = SimpleNamespace(directorio_documentos_privados=CARPETA_DOCUMENTOS)
            async with AsyncClient(transport=ASGITransport(app=api), base_url="http://laboratorio") as http:
                with patch.object(firma, "_persistencia", return_value=configuracion):
                    abierta = (await http.get(ruta)).raise_for_status().json()
                    subida = await http.post(
                        f"/api/firma-movil/{token}/firmar", json={"rubrica_png": rubrica()}
                    )
                    recibida = (await http.get(ruta)).raise_for_status().json()
                    vista_web = (await http.get(f"{ruta}/web")).raise_for_status().json()
            comprobar(
                "La API HTTP distingue QR abierto de rúbrica recibida",
                abierta["estado"] == recibida["estado"] == "ABIERTA"
                and not abierta["rubrica_recibida"]
                and recibida["rubrica_recibida"]
                and subida.raise_for_status().json() == {"estado": "RECIBIDA"}
                and vista_web["rubrica_png"].startswith("data:image/png;base64,"),
            )
            await firma_movil.recibir_rubrica(sesion, token, rubrica(), CARPETA_DOCUMENTOS)
            await sesion.commit()
            tras_envio = await firma_movil.solicitud_web(
                sesion, solicitud["solicitud_id"], datos_lab["director"]
            )
            comprobar(
                "El envío móvil mantiene el borrador vigente",
                tras_envio["borrador_vigente"] and tras_envio["estado_documento"] == "PENDIENTE_FIRMA",
            )
            for rol, puede_ubicar in (("generador", False), ("director", True)):
                estado_qr = await firma_movil.estado_solicitud(
                    sesion,
                    solicitud["solicitud_id"],
                    datos_lab[rol],
                    ver_todas=puede_ubicar,
                    directorio=CARPETA_DOCUMENTOS,
                )
                comprobar(
                    f"El estado del QR para {rol} refleja recepción y acceso",
                    estado_qr["estado"] == "ABIERTA"
                    and estado_qr["rubrica_recibida"]
                    and estado_qr["puede_ubicar"] is puede_ubicar,
                )
            png_recibido = firma_movil.exigir_rubrica(fila, CARPETA_DOCUMENTOS)
            comprobar(
                "La rúbrica de QR corresponde a esta solicitud",
                png_recibido == firma_movil.validar_rubrica(rubrica()),
            )
            async with AsyncClient(
                transport=ASGITransport(app=api),
                base_url="http://laboratorio",
                cookies={NOMBRE_COOKIE_CSRF: "csrf-laboratorio"},
                headers={NOMBRE_CABECERA_CSRF: "csrf-laboratorio"},
            ) as http:
                with patch.object(firma, "_persistencia", return_value=configuracion):
                    ubicacion_http = await http.post(f"{ruta}/ubicacion", json=ubicacion.model_dump())
            confirmacion = ubicacion_http.raise_for_status().json()["confirmacion"]
            comprobar(
                "La ruta HTTP confirma la página y coordenadas para la sesión web",
                verificar_confirmacion(confirmacion, fila, id_sesion, png_recibido) == ubicacion,
            )
            argumentos = {
                "solicitud_id": solicitud["solicitud_id"],
                "usuario_id": datos_lab["director"],
                "sesion_id": id_sesion,
                "confirmacion": confirmacion,
                "acepto": True,
                "directorio": CARPETA_DOCUMENTOS,
                "request": peticion,
            }
            comprobar(
                "Otro usuario no puede consultar el PDF web",
                await esperar_error(
                    "SOLICITUD_NO_ENCONTRADA",
                    firma_movil.solicitud_web(sesion, solicitud["solicitud_id"], datos_lab["generador"]),
                ),
            )
            comprobar(
                "La confirmación no se puede usar desde otra sesión",
                await esperar_error(
                    "UBICACION_NO_CONFIRMADA",
                    firma_movil.firmar_web(
                        sesion, codigo_totp=codigo_malo, **(argumentos | {"sesion_id": uuid.uuid4()})
                    ),
                ),
            )
            async with AsyncClient(
                transport=ASGITransport(app=api),
                base_url="http://laboratorio",
                cookies={NOMBRE_COOKIE_CSRF: "csrf-laboratorio"},
                headers={NOMBRE_CABECERA_CSRF: "csrf-laboratorio"},
            ) as http:
                with patch.object(firma, "_persistencia", return_value=configuracion):
                    datos_firma = {"confirmacion": confirmacion, "acepto": True}
                    incorrecto = await http.post(
                        f"{ruta}/firmar", json=datos_firma | {"codigo_totp": codigo_malo}
                    )
                    correcto = await http.post(
                        f"{ruta}/firmar",
                        json=datos_firma | {"codigo_totp": pyotp.TOTP(datos_lab["secreto"]).now()},
                    )
                    descarga = await http.get(f"{ruta}/pdf", params={"firmado": "true"})
            comprobar(
                "TOTP web incorrecto permite reintentar por HTTP con la misma ubicación",
                incorrecto.status_code == 422 and incorrecto.json()["error"]["codigo"] == "TOTP_INVALIDO",
            )
            resultado = correcto.raise_for_status().json()
            comprobar(
                "La API descarga el PDF firmado",
                descarga.raise_for_status().headers["content-type"] == "application/pdf"
                and descarga.content.startswith(b"%PDF-")
                and descarga.content != borrador,
            )
            comprobar(
                "La misma confirmación no duplica la firma web",
                await esperar_error(
                    "SOLICITUD_CERRADA",
                    firma_movil.firmar_web(sesion, codigo_totp=codigo_malo, **argumentos),
                ),
            )
            comprobar(
                "Firma aprobada con rúbrica + TOTP",
                resultado["estado"] == "APROBADA" and resultado["codigo_verificacion"].startswith("F-"),
            )
            comprobar(
                "Token de un solo uso (reutilizarlo falla)",
                await esperar_error(
                    "SOLICITUD_CERRADA",
                    firma_movil.recibir_rubrica(sesion, token, rubrica(), CARPETA_DOCUMENTOS),
                ),
            )
            await sesion.rollback()

            estado = await firma_movil.estado_solicitud(
                sesion,
                solicitud["solicitud_id"],
                datos_lab["generador"],
                ver_todas=False,
                directorio=CARPETA_DOCUMENTOS,
            )
            comprobar(
                "El PC ve la solicitud aprobada y el documento firmado",
                estado["estado"] == "APROBADA" and estado["estado_documento"] == "FIRMADO",
            )
            comprobar(
                "Otro usuario no ve la solicitud",
                await esperar_error(
                    "SOLICITUD_NO_ENCONTRADA",
                    firma_movil.estado_solicitud(
                        sesion,
                        solicitud["solicitud_id"],
                        datos_lab["sin_totp"],
                        ver_todas=False,
                        directorio=CARPETA_DOCUMENTOS,
                    ),
                ),
            )
    finally:
        await motor.dispose()

    # --- Verificación en la base (como dueño de las tablas nuevas) ---
    con = await lab.conectar(USUARIO_VERIFICACION)
    try:
        documento = solicitud["documento_id"]
        versiones = await con.fetch(
            "SELECT numero_version, sha256, ubicacion_privada FROM esart_firma.versiones_documento WHERE documento_id=$1 ORDER BY numero_version",
            documento,
        )
        comprobar(
            "Versión 1 (borrador) y versión 2 (firmada)", [v["numero_version"] for v in versiones] == [1, 2]
        )
        final = (CARPETA_DOCUMENTOS / versiones[1]["ubicacion_privada"]).read_bytes()
        import hashlib

        comprobar(
            "PDF final íntegro (sha256 registrado)",
            hashlib.sha256(final).hexdigest() == versiones[1]["sha256"].strip(),
        )
        from io import BytesIO

        from pypdf import PdfReader

        original = (CARPETA_DOCUMENTOS / versiones[0]["ubicacion_privada"]).read_bytes()
        anterior, firmado = PdfReader(BytesIO(original)), PdfReader(BytesIO(final))
        comprobar(
            "El PDF web conserva contenido y páginas y agrega la rúbrica",
            [p.extract_text() for p in anterior.pages] == [p.extract_text() for p in firmado.pages]
            and len(firmado.pages[0].images) == len(anterior.pages[0].images) + 1,
        )
        consentimiento = await con.fetchval(
            "SELECT c.documento_sha256 FROM esart_firma.consentimientos_firma c JOIN esart_firma.solicitudes_firma s ON s.id=c.solicitud_id WHERE s.documento_id=$1",
            documento,
        )
        comprobar(
            "El consentimiento sella el hash del borrador revisado",
            consentimiento.strip() == versiones[0]["sha256"].strip(),
        )
        comprobar(
            "Desafío FIRMAR registrado y consumido",
            await con.fetchval(
                "SELECT count(*) FROM esart_firma.desafios_autenticacion WHERE proposito='FIRMAR' AND consumido_en IS NOT NULL"
            )
            == 1,
        )
        comprobar(
            "Firma RUBRICA_ELECTRONICA con hashes",
            await con.fetchval(
                "SELECT count(*) FROM esart_firma.firmas_certificado WHERE metodo='RUBRICA_ELECTRONICA' AND pdf_resultante_sha256=$1",
                versiones[1]["sha256"],
            )
            == 1,
        )
        clases = sorted(
            await con.fetch("SELECT clase FROM esart_firma.evidencias WHERE documento_id=$1", documento),
            key=lambda f: f["clase"],
        )
        comprobar(
            "Evidencias: PDF original, rúbrica y PDF firmado",
            [c["clase"] for c in clases] == ["PDF_FIRMADO", "PDF_ORIGINAL", "RUBRICA"],
        )
        eventos = await con.fetch("SELECT * FROM esart_firma.auditoria_eventos ORDER BY id")
        cadena = all(
            e["hash_anterior"] == (eventos[i - 1]["hash_evento"] if i else None)
            for i, e in enumerate(eventos)
        )
        for e in eventos:
            campos = {
                "evento_id": str(e["evento_id"]),
                "actor_id": e["actor_id"],
                "correlacion_id": str(e["correlacion_id"]),
                "accion": e["accion"],
                "recurso_tipo": e["recurso_tipo"],
                "recurso_id": e["recurso_id"],
                "resultado": e["resultado"],
                "detalle": json.loads(e["detalle_filtrado"]),
            }
            cadena = (
                cadena
                and hash_evento_firma(e["hash_anterior"].strip() if e["hash_anterior"] else None, campos)
                == e["hash_evento"].strip()
            )
        acciones = [e["accion"] for e in eventos]
        comprobar(
            "Auditoría encadenada: autorizaciones, solicitud y firma",
            cadena and "FIRMA_SOLICITADA" in acciones and "DOCUMENTO_FIRMADO" in acciones,
            f"{len(eventos)} eventos",
        )
        comprobar(
            "TOTP inválido auditado en seguridad",
            await con.fetchval("SELECT count(*) FROM seguridad.auditoria WHERE accion='TOTP_INVALIDO'") >= 1,
        )
        # Enlace vencido: se fuerza la expiración de otra solicitud.
        await con.execute(
            "UPDATE esart_firma.solicitudes_firma SET expira_en = creada_en + interval '1 second' WHERE estado = 'PENDIENTE'"
        )
    finally:
        await con.close()


async def vencida(lab: Laboratorio) -> None:
    """Una solicitud nueva que vence antes de abrirse queda EXPIRADA y no se puede firmar."""
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from aplicacion.nucleo.errores import ErrorAplicacion
    from aplicacion.rutas.verificacion import armar_datos_documento
    from aplicacion.servicios import firma_movil

    motor = create_async_engine(lab.url("esart_aplicacion"), connect_args={"ssl": False})
    try:
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            from sqlalchemy import text

            generador = await sesion.scalar(
                text("SELECT id FROM esart_ref.usuarios WHERE usuario='generador'")
            )
            director = next(
                f
                for f in await firma_movil.listar_firmantes(sesion, "OFICIO_REMISORIO")
                if f["nombre"].startswith("CR")
            )
            fila, datos = await armar_datos_documento(sesion, "1024589632", generador, "generador")
            respuesta, _ = await firma_movil.solicitar_firma(
                sesion,
                datos=datos,
                tipo="OFICIO_REMISORIO",
                personal_id=fila.id,
                autorizacion_id=director["autorizacion_id"],
                usuario_id=generador,
                directorio=CARPETA_DOCUMENTOS,
                request=Peticion(),
            )
            await sesion.commit()
        con = await lab.conectar("esart_migrador")
        await con.execute(
            "UPDATE esart_firma.solicitudes_firma SET creada_en = now() - interval '20 minutes', expira_en = now() - interval '5 minutes' WHERE id=$1",
            respuesta["solicitud_id"],
        )
        await con.close()
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            resumen = await firma_movil.abrir_solicitud(sesion, respuesta["token"])
            await sesion.commit()
            try:
                await firma_movil.pdf_borrador(sesion, respuesta["token"], CARPETA_DOCUMENTOS)
                cerrado = False
            except ErrorAplicacion as error:
                cerrado = error.codigo == "SOLICITUD_CERRADA"
            comprobar("Enlace vencido: EXPIRADA y sin borrador", resumen["estado"] == "EXPIRADA" and cerrado)
    finally:
        await motor.dispose()


async def estado_firma(lab: Laboratorio) -> str:
    """Lo que respondería la API (como esart_aplicacion) antes de cualquier operación de firma."""
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from aplicacion.nucleo.errores import ErrorAplicacion
    from aplicacion.servicios.firma_movil import verificar_estructura_firma

    motor = create_async_engine(lab.url("esart_aplicacion"), connect_args={"ssl": False})
    try:
        async with AsyncSession(motor) as sesion:
            await verificar_estructura_firma(sesion)
            return "OK"
    except ErrorAplicacion as error:
        return error.codigo
    finally:
        await motor.dispose()


async def principal(lab: Laboratorio) -> None:
    await crear_base(lab, "p0014_cursos_del_instructor")
    await instalar_heredado(lab)
    comprobar(
        "Sin p0018: mensaje claro FIRMA_NO_DISPONIBLE (no error interno)",
        await estado_firma(lab) == "FIRMA_NO_DISPONIBLE",
    )
    lab.alembic("upgrade", "p0030_firma_documental")
    comprobar(
        "Con p0018 sin p0019: también FIRMA_NO_DISPONIBLE", await estado_firma(lab) == "FIRMA_NO_DISPONIBLE"
    )
    lab.alembic("upgrade", "p0031_firma_movil")
    comprobar("Con p0019: la firma queda disponible", await estado_firma(lab) == "OK")
    con = await lab.conectar("esart_migrador")
    comprobar(
        "Copia migrada hasta p0019",
        await con.fetchval("SELECT version_num FROM esart.alembic_version") == "p0031_firma_movil",
    )
    await con.close()
    await flujo(lab)
    await vencida(lab)


def main() -> int:
    lab = Laboratorio()
    try:
        lab.iniciar()
        asyncio.run(principal(lab))
    finally:
        lab.detener()
        import shutil

        shutil.rmtree(CARPETA_DOCUMENTOS, ignore_errors=True)
    fallidas = [r for r in RESULTADOS if not r[1]]
    print(f"\n{len(RESULTADOS) - len(fallidas)}/{len(RESULTADOS)} comprobaciones correctas")
    return 1 if fallidas else 0


if __name__ == "__main__":
    sys.exit(main())
