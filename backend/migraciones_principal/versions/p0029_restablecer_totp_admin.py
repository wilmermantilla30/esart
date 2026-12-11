"""Permite auditar y autorizar el restablecimiento administrativo del autenticador."""

from alembic import op

revision = "p0029_restablecer_totp_admin"
down_revision = "p0028_integracion_vulcano"
branch_labels = None
depends_on = None

ACCION_NUEVA = "TOTP_RESTABLECIDO"
RESTRICCION_ACCIONES = "ck_auditoria_eventos_ck_auditoria_eventos_accion"

# Lista completa vigente tras p0028 (integración con Vulcano) más la acción nueva: el CHECK se recrea entero.
ACCIONES = (
    "LOGIN_EXITOSO", "LOGIN_FALLIDO", "USUARIO_BLOQUEADO", "USUARIO_DESBLOQUEADO",
    "CIERRE_SESION", "CONSULTA_ARTILLERO", "CONSULTA_HABILITADOS", "CONSULTA_NO_HABILITADOS",
    "CONSULTA_RESUMEN", "ACCESO_DENEGADO", "PERMISOS_ROL_MODIFICADOS",
    "PERMISOS_USUARIO_MODIFICADOS", "USUARIO_CREADO", "IMPORTACION_EXCEL", "USUARIO_ACTIVADO",
    "USUARIO_DESACTIVADO", "CONTRASENA_RESTABLECIDA", "CONTRASENA_CAMBIADA",
    "PARAMETROS_ACTUALIZADOS", "PLANTILLA_PUBLICADA", "PLANTILLA_DESCARGADA", "PLANTILLA_RETIRADA",
    "INSTRUCTOR_REGISTRADO", "INSTRUCTOR_ACTUALIZADO", "INSTRUCTOR_ACTIVADO", "INSTRUCTOR_DESACTIVADO",
    "PERSONAL_REGISTRADO", "MALLA_CURRICULAR_CARGADA", "TIPO_CURSO_CREADO",
    "INSTRUCTOR_MATERIA_ASIGNADO", "CURSO_MALLA_ASIGNADA", "NOTAS_ENTREGADAS", "NOTAS_APROBADAS",
    "NOTAS_DEVUELTAS", "NOTAS_REABIERTAS", "CONSEJO_DECISION_REGISTRADA", "CURSO_CERRADO",
    "SESIONES_CERRADAS", "INTEGRACION_VERIFICACION", "INTEGRACION_BUSQUEDA_PADRON",
    "INTEGRACION_REVISION_PADRON", "INTEGRACION_DISPAROS", "INTEGRACION_ACCESO_DENEGADO", ACCION_NUEVA,
)  # fmt: skip


def upgrade():
    acciones = ", ".join(f"'{accion}'" for accion in ACCIONES)
    op.execute(f"ALTER TABLE esart.auditoria_eventos DROP CONSTRAINT {RESTRICCION_ACCIONES}")
    op.execute(
        f"ALTER TABLE esart.auditoria_eventos ADD CONSTRAINT {RESTRICCION_ACCIONES} "
        f"CHECK (accion IN ({acciones}))"
    )
    op.execute("""
        INSERT INTO seguridad.politicas_accion
            (codigo, nombre, descripcion, modulo, permiso_requerido, requiere_totp, activa, vigencia_segundos)
        VALUES
            ('USUARIO_RESTABLECER_TOTP', 'Restablecer autenticador de usuario',
             'Restablecimiento administrativo con contraseña y TOTP vigentes', 'SEGURIDAD',
             'usuarios:restablecer_totp', true, true, 120)
        ON CONFLICT (codigo) DO UPDATE SET
            permiso_requerido = EXCLUDED.permiso_requerido,
            requiere_totp = true,
            activa = true,
            vigencia_segundos = EXCLUDED.vigencia_segundos
    """)


def downgrade():
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM esart.auditoria_eventos WHERE accion = '{ACCION_NUEVA}') THEN
            RAISE EXCEPTION 'No se puede revertir: existen eventos TOTP_RESTABLECIDO en auditoría';
          END IF;
        END $$
    """)
    op.execute("DELETE FROM seguridad.politicas_accion WHERE codigo = 'USUARIO_RESTABLECER_TOTP'")
    acciones = ", ".join(f"'{accion}'" for accion in ACCIONES if accion != ACCION_NUEVA)
    op.execute(f"ALTER TABLE esart.auditoria_eventos DROP CONSTRAINT {RESTRICCION_ACCIONES}")
    op.execute(
        f"ALTER TABLE esart.auditoria_eventos ADD CONSTRAINT {RESTRICCION_ACCIONES} "
        f"CHECK (accion IN ({acciones}))"
    )
