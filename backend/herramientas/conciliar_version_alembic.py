"""Concilia esart.alembic_version tras unir la rama Firma-digital con desarrollo.

En la rama Firma-digital la cadena era:
    p0016_cursos_artilleros -> p0017_restablecer_totp_admin -> p0018_firma_documental -> p0019_firma_movil
Al unirla con desarrollo, esas tres revisiones pasaron a ser p0028/p0029/p0030 y quedaron DESPUÉS
de las migraciones del Sprint 2 (p0017_malla_curricular ... p0027_cerrar_sesiones), y p0016 cambió
su identificador a p0016_cursos_artilleros_importacion.

Una base marcada como p0019_firma_movil tiene aplicado p0016 y la firma, pero no el Sprint 2. Este
script la deja en p0016_cursos_artilleros_importacion para que `alembic upgrade head` aplique
p0017..p0027 y vuelva a pasar por p0028..p0030 (que toleran repetirse: recrean el CHECK, usan
ON CONFLICT, adoptan las tablas de firma existentes y repiten GRANT).

Por defecto solo consulta. Con --aplicar cambia únicamente esart.alembic_version, en una transacción,
y solo si todas las comprobaciones son correctas.

Uso (desde backend):
    .venv\\Scripts\\python.exe herramientas\\conciliar_version_alembic.py
    .venv\\Scripts\\python.exe herramientas\\conciliar_version_alembic.py --aplicar
"""

import argparse
import asyncio
import os
import sys
import warnings
from getpass import GetPassWarning, getpass

from sqlalchemy import URL, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

ROL = "esart_migrador"
BASE = "esart_db"
VERSION_VIEJA = "p0019_firma_movil"
VERSION_DESTINO = "p0016_cursos_artilleros_importacion"
ACCION_TOTP = "TOTP_RESTABLECIDO"
TABLAS_SPRINT2 = (
    "versiones_malla",
    "cursos_materias_instructor",
    "entregas_notas",
    "notas_entrega",
    "notas_oficiales",
    "habilitaciones_materia",
    "decisiones_consejo",
    "resultados_curso",
    "items_campana",
    "items_entrega",
)


def url_migradora():
    existente = os.environ.get("ESART_MIGRACIONES_URL")
    if existente:
        url = make_url(existente)
        print("Usando ESART_MIGRACIONES_URL de esta terminal.")
    else:
        if not sys.stdin.isatty():
            raise RuntimeError("Se requiere una terminal interactiva para introducir la clave.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            clave = getpass(f"Clave de {ROL} en 127.0.0.1:5432/{BASE}: ")
        url = URL.create(
            "postgresql+asyncpg", username=ROL, password=clave, host="127.0.0.1", port=5432, database=BASE
        )
    if (
        url.drivername != "postgresql+asyncpg"
        or url.username != ROL
        or url.database != BASE
        or url.host not in {"127.0.0.1", "::1", "localhost"}
    ):
        raise RuntimeError(f"Se requiere una URL directa de {ROL} a {BASE} local.")
    print(f"Conectando a {url.host!r}:{url.port}/{url.database} como {url.username}")
    return url


def diagnosticar(conexion):
    versiones = conexion.execute(text("SELECT version_num FROM esart.alembic_version")).scalars().all()
    largo = conexion.scalar(
        text("""
        SELECT character_maximum_length FROM information_schema.columns
        WHERE table_schema = 'esart' AND table_name = 'alembic_version' AND column_name = 'version_num'
    """)
    )
    presentes = (
        conexion.execute(
            text("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'esart' AND table_name = ANY(:tablas)
            ORDER BY table_name
        """),
            {"tablas": list(TABLAS_SPRINT2)},
        )
        .scalars()
        .all()
    )
    eventos_totp = conexion.scalar(
        text("SELECT count(*) FROM esart.auditoria_eventos WHERE accion = :accion"), {"accion": ACCION_TOTP}
    )
    return versiones, largo, presentes, eventos_totp


def problemas(versiones, presentes, eventos_totp):
    encontrados = []
    if versiones == [VERSION_DESTINO]:
        encontrados.append(f"La base ya está en {VERSION_DESTINO}: ejecute `alembic upgrade head`.")
    elif versiones != [VERSION_VIEJA]:
        encontrados.append(f"Se esperaba {VERSION_VIEJA} y la base tiene {versiones}. No se toca nada.")
    if presentes:
        encontrados.append(
            "Ya existen tablas del Sprint 2 (" + ", ".join(presentes) + "): estado parcial, "
            "hay que revisarlo a mano antes de reaplicar p0017..p0027."
        )
    if eventos_totp:
        encontrados.append(
            f"Hay {eventos_totp} eventos {ACCION_TOTP} en auditoría: p0017..p0027 recrean el CHECK sin "
            "esa acción y fallarían. Hay que ajustar esas migraciones antes de continuar."
        )
    return encontrados


async def principal(aplicar):
    motor = create_async_engine(url_migradora(), hide_parameters=True)
    try:
        try:
            conexion_inicial = await motor.connect()
        except OSError as error:
            print(f"\nNo se pudo conectar a PostgreSQL: {error}")
            print(
                "Si se usó ESART_MIGRACIONES_URL, quítela con "
                "`Remove-Item Env:ESART_MIGRACIONES_URL` y vuelva a ejecutar para que pida la clave."
            )
            return 2
        await conexion_inicial.close()
        async with motor.begin() as conexion:
            versiones, largo, presentes, eventos_totp = await conexion.run_sync(diagnosticar)
            print(f"Versión registrada:         {versiones}")
            print(f"Largo de version_num:       {largo}")
            print(f"Tablas del Sprint 2:        {presentes or 'ninguna (no aplicado)'}")
            print(f"Eventos {ACCION_TOTP}:  {eventos_totp}")

            encontrados = problemas(versiones, presentes, eventos_totp)
            if encontrados:
                print("\nNo se puede conciliar automáticamente:")
                for problema in encontrados:
                    print(f"  - {problema}")
                return 1
            if not aplicar:
                print(f"\nTodo correcto. Con --aplicar se dejará la base en {VERSION_DESTINO}.")
                return 0

            if largo is not None and largo < 64:
                await conexion.execute(
                    text("ALTER TABLE esart.alembic_version ALTER COLUMN version_num TYPE VARCHAR(64)")
                )
            await conexion.execute(
                text("UPDATE esart.alembic_version SET version_num = :nueva WHERE version_num = :vieja"),
                {"nueva": VERSION_DESTINO, "vieja": VERSION_VIEJA},
            )
            print(f"\nBase marcada en {VERSION_DESTINO}. Siguiente paso: `alembic upgrade head`.")
            return 0
    finally:
        await motor.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--aplicar", action="store_true", help="Cambiar esart.alembic_version.")
    sys.exit(asyncio.run(principal(parser.parse_args().aplicar)))
