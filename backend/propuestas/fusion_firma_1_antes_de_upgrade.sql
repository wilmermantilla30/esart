-- Fusión de la rama Firma-digital con desarrollo — PASO 1 de 3 (solo para una esart_db que quedó en
-- p0019_firma_movil, la cadena vieja de la rama de firma).
-- NO EJECUTAR DESDE LA APLICACION. Ejecutar a mano con psql como el DUEÑO de esart.alembic_version
-- (normalmente postgres; esart_migrador no puede cambiar el tipo de la columna).
--
-- Por qué: al fusionar, la firma quedó DESPUÉS de lo de desarrollo:
--   p0016_cursos_artilleros_importacion → p0017_malla_curricular … p0027_cerrar_sesiones
--   → p0029_restablecer_totp_admin → p0030_firma_documental → p0031_firma_movil
-- Esta base tiene aplicadas la p0016 (con el id corto «p0016_cursos_artilleros») y la firma vieja
-- (p0017_restablecer_totp_admin, p0018_firma_documental, p0019_firma_movil), pero NO p0017..p0027 de
-- desarrollo. Este paso solo mueve el marcador de Alembic a la p0016 con su id nuevo; no toca datos.
--
-- Después:
--   PASO 2 (tú): alembic upgrade p0029_restablecer_totp_admin
--          aplica p0017..p0027 de desarrollo y p0028 (vuelve a permitir TOTP_RESTABLECIDO en auditoría;
--          es idempotente con lo que ya aplicó la firma vieja).
--   PASO 3 (tú): fusion_firma_3_despues_de_upgrade.sql  (marca p0029/p0030, que ya están aplicadas).
--
-- Recomendado: hacer antes un respaldo (pg_dump) de esart_db.

\set ON_ERROR_STOP on
BEGIN;

DO $$
DECLARE
    actual text;
    eventos bigint;
BEGIN
    SELECT version_num INTO STRICT actual FROM esart.alembic_version;
    IF actual <> 'p0019_firma_movil' THEN
        RAISE EXCEPTION 'Se esperaba p0019_firma_movil y la base está en %. No se cambia nada.', actual;
    END IF;

    -- p0017_malla_curricular … p0027 recrean el CHECK de acciones sin TOTP_RESTABLECIDO (lo vuelve a
    -- agregar p0028). Si ya hay eventos con esa acción, esas migraciones fallarían a mitad de camino.
    SELECT count(*) INTO eventos FROM esart.auditoria_eventos WHERE accion = 'TOTP_RESTABLECIDO';
    IF eventos > 0 THEN
        RAISE EXCEPTION 'Hay % eventos TOTP_RESTABLECIDO en esart.auditoria_eventos: avise antes de seguir '
                        '(la auditoría no se borra; hay que ajustar el orden de las migraciones).', eventos;
    END IF;
END $$;

-- Lo que hace la p0016 de desarrollo: su id tiene 35 caracteres y version_num era varchar(32).
-- ALTER exige ser dueño de la tabla (normalmente postgres): por eso este paso se ejecuta como postgres.
DO $$
BEGIN
    IF (SELECT character_maximum_length FROM information_schema.columns
         WHERE table_schema = 'esart' AND table_name = 'alembic_version'
           AND column_name = 'version_num') < 64 THEN
        ALTER TABLE esart.alembic_version ALTER COLUMN version_num TYPE varchar(64);
    END IF;
END $$;

UPDATE esart.alembic_version
   SET version_num = 'p0016_cursos_artilleros_importacion'
 WHERE version_num = 'p0019_firma_movil';

SELECT version_num AS version_tras_paso_1 FROM esart.alembic_version;
COMMIT;
