"""
Llaves de la API de integración con sistemas externos (INT-01, contrato de integración §2.2).

Uso, desde backend/:
    python -m herramientas.llaves_integracion crear --sistema VULCANO --nombre vulcano-2026-12
        --ip 10.10.0.25 [--ip 10.10.0.26] [--alcance HABILITACION_CONSULTAR ...] [--vence-dias 365]
    python -m herramientas.llaves_integracion listar
    python -m herramientas.llaves_integracion revocar --nombre vulcano-2026-12

- La llave se muestra UNA sola vez, al crearla. En la base solo queda su huella SHA-256: si se
  pierde, se crea otra y se revoca la anterior.
- Entréguela al administrador del otro sistema por un medio seguro; va en su .env, nunca en el código.
- Sin --alcance, la llave recibe los cuatro alcances del contrato.
- Usa la conexión de la API (.env, cuenta esart_aplicacion).
"""

import argparse
import asyncio
import ipaddress
import re
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from aplicacion.base_datos.sesion import cerrar_motor_base_datos, obtener_fabrica_sesiones
from aplicacion.seguridad.integracion import ALCANCES, generar_llave

PATRON_SISTEMA = re.compile(r"^[A-Z][A-Z0-9_]{1,29}$")
PATRON_NOMBRE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,59}$")


class DatosInvalidos(ValueError):
    """Un argumento no cumple el formato; el mensaje explica cuál."""


def validar_datos(
    sistema: str, nombre: str, ips: list[str], alcances: list[str] | None
) -> tuple[list[str], list[str]]:
    """Revisa formatos antes de tocar la base. Devuelve (ips normalizadas, alcances)."""
    if not PATRON_SISTEMA.match(sistema):
        raise DatosInvalidos("--sistema: solo mayúsculas, números y guion bajo (ej. VULCANO).")
    if not PATRON_NOMBRE.match(nombre):
        raise DatosInvalidos(
            "--nombre: de 3 a 60 caracteres en minúscula, números, punto, guion (ej. vulcano-2026-12)."
        )
    if not ips:
        raise DatosInvalidos("Indique al menos una --ip del servidor del otro sistema.")
    normalizadas = []
    for ip in ips:
        try:
            red = ipaddress.ip_network(ip, strict=False)
        except ValueError:
            raise DatosInvalidos(f"--ip inválida: {ip}") from None
        if red.num_addresses > 256:
            raise DatosInvalidos(f"--ip {ip}: rango demasiado amplio (máximo /24).")
        normalizadas.append(str(red))
    elegidos = alcances or list(ALCANCES)
    desconocidos = [a for a in elegidos if a not in ALCANCES]
    if desconocidos:
        raise DatosInvalidos(
            f"--alcance desconocido: {', '.join(desconocidos)}. Válidos: {', '.join(ALCANCES)}."
        )
    return normalizadas, list(dict.fromkeys(elegidos))


async def crear_llave(
    sesion: AsyncSession,
    *,
    sistema: str,
    nombre: str,
    ips: list[str],
    alcances: list[str] | None = None,
    vence_dias: int | None = None,
) -> str:
    """Crea la credencial y devuelve la llave (la única vez que existe en claro)."""
    ips_normalizadas, alcances_elegidos = validar_datos(sistema, nombre, ips, alcances)
    existe = await sesion.scalar(
        text("SELECT 1 FROM esart_ref.credenciales_integracion WHERE nombre = :nombre"), {"nombre": nombre}
    )
    if existe:
        raise DatosInvalidos(f"Ya existe una llave con el nombre {nombre}.")
    llave, huella = generar_llave()
    vence_en = datetime.now(UTC) + timedelta(days=vence_dias) if vence_dias else None
    await sesion.execute(
        text("""
            INSERT INTO esart_ref.credenciales_integracion
                (sistema, nombre, huella, alcances, ips_permitidas, vence_en)
            VALUES (:sistema, :nombre, :huella, CAST(:alcances AS text[]), CAST(:ips AS inet[]), :vence_en)
        """),
        {
            "sistema": sistema,
            "nombre": nombre,
            "huella": huella,
            "alcances": alcances_elegidos,
            "ips": ips_normalizadas,
            "vence_en": vence_en,
        },
    )
    await sesion.commit()
    return llave


async def listar_llaves(sesion: AsyncSession) -> list:
    """Llaves sin la huella: nombre, sistema, alcances, IP, estado y fechas."""
    return (
        await sesion.execute(
            text("""
                SELECT nombre, sistema, alcances, CAST(ips_permitidas AS text[]) AS ips, activa,
                       creada_en, vence_en, ultimo_uso_en, revocada_en
                FROM esart_ref.credenciales_integracion
                ORDER BY sistema, creada_en
            """)
        )
    ).all()


async def revocar_llave(sesion: AsyncSession, nombre: str) -> bool:
    """Revoca de inmediato. Devuelve False si no existe o ya estaba revocada."""
    revocada = await sesion.scalar(
        text("""
            UPDATE esart_ref.credenciales_integracion
            SET activa = false, revocada_en = now()
            WHERE nombre = :nombre AND activa
            RETURNING id
        """),
        {"nombre": nombre},
    )
    await sesion.commit()
    return revocada is not None


def construir_argumentos() -> argparse.ArgumentParser:
    analizador = argparse.ArgumentParser(
        prog="python -m herramientas.llaves_integracion",
        description="Llaves de la API de integración con sistemas externos.",
    )
    comandos = analizador.add_subparsers(dest="comando", required=True)
    crear = comandos.add_parser("crear", help="Crea una llave y la muestra una sola vez.")
    crear.add_argument("--sistema", required=True, help="Sistema externo en mayúsculas, ej. VULCANO.")
    crear.add_argument("--nombre", required=True, help="Nombre único de la llave, ej. vulcano-2026-12.")
    crear.add_argument("--ip", action="append", default=[], help="IP (o red hasta /24) permitida. Repetible.")
    crear.add_argument("--alcance", action="append", choices=ALCANCES, help="Alcance permitido. Repetible.")
    crear.add_argument("--vence-dias", type=int, help="Días de vigencia (sin él, no vence).")
    comandos.add_parser("listar", help="Llaves con su estado (nunca la llave ni su huella).")
    revocar = comandos.add_parser("revocar", help="Revoca una llave de inmediato.")
    revocar.add_argument("--nombre", required=True)
    return analizador


async def ejecutar(argumentos: argparse.Namespace) -> int:
    try:
        async with obtener_fabrica_sesiones()() as sesion:
            if argumentos.comando == "crear":
                llave = await crear_llave(
                    sesion,
                    sistema=argumentos.sistema,
                    nombre=argumentos.nombre,
                    ips=argumentos.ip,
                    alcances=argumentos.alcance,
                    vence_dias=argumentos.vence_dias,
                )
                print(f"Llave creada para {argumentos.sistema} ({argumentos.nombre}).")
                print("Cópiela ahora: no se vuelve a mostrar y ESART no la guarda.")
                print()
                print(llave)
                print()
                return 0
            if argumentos.comando == "listar":
                for fila in await listar_llaves(sesion):
                    estado = "ACTIVA" if fila.activa else f"REVOCADA {fila.revocada_en:%Y-%m-%d}"
                    print(
                        f"{fila.nombre} | {fila.sistema} | {estado} | IP: {', '.join(fila.ips)} | "
                        f"alcances: {', '.join(fila.alcances)} | vence: {fila.vence_en or '-'} | "
                        f"último uso: {fila.ultimo_uso_en or '-'}"
                    )
                return 0
            if await revocar_llave(sesion, argumentos.nombre):
                print(f"Llave {argumentos.nombre} revocada.")
                return 0
            print(f"No hay una llave activa con el nombre {argumentos.nombre}.", file=sys.stderr)
            return 1
    except DatosInvalidos as error:
        print(str(error), file=sys.stderr)
        return 2
    finally:
        await cerrar_motor_base_datos()


def principal() -> None:
    sys.exit(asyncio.run(ejecutar(construir_argumentos().parse_args())))


if __name__ == "__main__":
    principal()
