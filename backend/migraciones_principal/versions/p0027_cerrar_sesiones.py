"""S2-04: cerrar las sesiones abiertas de un usuario desde Gestión de usuarios.

Decisiones (SS.Mantilla, 2026-12-03):
- Botón "Cerrar sesiones" en cada usuario con sesiones abiertas; pide confirmación, no TOTP
  (igual que desactivar, desbloquear o restablecer la contraseña).
- Nadie cierra sus propias sesiones desde ahí (para eso está "Cerrar sesión").
- Queda auditado con una acción propia, SESIONES_CERRADAS, con el usuario afectado y cuántas
  sesiones se cerraron.

Cambios:
- Solo la lista de acciones de la auditoría (no hay tablas nuevas: se reusa esart.sesiones_usuario).
"""

from alembic import op

revision = "p0027_cerrar_sesiones"
down_revision = "p0026_campana_capinte"
branch_labels = None
depends_on = None

# Mismo nombre de restricción que recrearon las migraciones anteriores (última: p0025).
NOMBRE_RESTRICCION = "ck_auditoria_eventos_ck_auditoria_eventos_accion"
ACCIONES_ANTERIORES = (
    "LOGIN_EXITOSO",
    "LOGIN_FALLIDO",
    "USUARIO_BLOQUEADO",
    "USUARIO_DESBLOQUEADO",
    "CIERRE_SESION",
    "CONSULTA_ARTILLERO",
    "CONSULTA_HABILITADOS",
    "CONSULTA_NO_HABILITADOS",
    "CONSULTA_RESUMEN",
    "ACCESO_DENEGADO",
    "PERMISOS_ROL_MODIFICADOS",
    "PERMISOS_USUARIO_MODIFICADOS",
    "USUARIO_CREADO",
    "IMPORTACION_EXCEL",
    "USUARIO_ACTIVADO",
    "USUARIO_DESACTIVADO",
    "CONTRASENA_RESTABLECIDA",
    "CONTRASENA_CAMBIADA",
    "PARAMETROS_ACTUALIZADOS",
    "PLANTILLA_PUBLICADA",
    "PLANTILLA_DESCARGADA",
    "PLANTILLA_RETIRADA",
    "INSTRUCTOR_REGISTRADO",
    "INSTRUCTOR_ACTUALIZADO",
    "INSTRUCTOR_ACTIVADO",
    "INSTRUCTOR_DESACTIVADO",
    "PERSONAL_REGISTRADO",
    "MALLA_CURRICULAR_CARGADA",
    "TIPO_CURSO_CREADO",
    "INSTRUCTOR_MATERIA_ASIGNADO",
    "CURSO_MALLA_ASIGNADA",
    "NOTAS_ENTREGADAS",
    "NOTAS_APROBADAS",
    "NOTAS_DEVUELTAS",
    "NOTAS_REABIERTAS",
    "CONSEJO_DECISION_REGISTRADA",
    "CURSO_CERRADO",
)
ACCIONES_NUEVAS = ("SESIONES_CERRADAS",)


def _restriccion_acciones(acciones: tuple[str, ...]) -> None:
    """Recrea el CHECK de la columna accion con la lista completa de acciones permitidas."""
    lista = ", ".join(f"'{accion}'" for accion in acciones)
    op.execute(f"ALTER TABLE esart.auditoria_eventos DROP CONSTRAINT {NOMBRE_RESTRICCION}")
    op.execute(
        f"ALTER TABLE esart.auditoria_eventos ADD CONSTRAINT {NOMBRE_RESTRICCION} CHECK (accion IN ({lista}))"  # noqa: S608
    )


def upgrade():
    _restriccion_acciones(ACCIONES_ANTERIORES + ACCIONES_NUEVAS)


def downgrade():
    # Solo funciona si no hay eventos con la acción nueva (la auditoría es inmutable).
    _restriccion_acciones(ACCIONES_ANTERIORES)
