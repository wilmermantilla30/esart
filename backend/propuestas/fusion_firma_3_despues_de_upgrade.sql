-- Fusión de la rama Firma-digital con desarrollo — PASO 3 de 3.
-- NO EJECUTAR DESDE LA APLICACION. Ejecutar a mano con psql como esart_migrador, solo después de:
--   PASO 1: fusion_firma_1_antes_de_upgrade.sql
--   PASO 2: alembic upgrade p0029_restablecer_totp_admin   (terminado sin errores)
--
-- p0030_firma_documental y p0031_firma_movil son las antiguas p0018/p0019 de la rama de firma, que esta
-- base ya tiene aplicadas. Volver a ejecutarlas no aporta nada: se comprueba que sus objetos existen y
-- solo se mueve el marcador de Alembic a p0031_firma_movil.

\set ON_ERROR_STOP on
BEGIN;

DO $$
DECLARE
    actual text;
BEGIN
    SELECT version_num INTO STRICT actual FROM esart.alembic_version;
    IF actual <> 'p0029_restablecer_totp_admin' THEN
        RAISE EXCEPTION 'Se esperaba p0029_restablecer_totp_admin y la base está en %. Termine el PASO 2.', actual;
    END IF;
    IF to_regclass('esart_firma.documentos') IS NULL
       OR to_regclass('esart_firma.versiones_documento') IS NULL THEN
        RAISE EXCEPTION 'Faltan esart_firma.documentos o versiones_documento: la firma vieja no estaba aplicada.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'esart_firma' AND table_name = 'identidades'
                      AND column_name = 'usuario_id') THEN
        RAISE EXCEPTION 'Falta esart_firma.identidades.usuario_id (p0018 vieja): no se marca nada.';
    END IF;
END $$;

UPDATE esart.alembic_version
   SET version_num = 'p0031_firma_movil'
 WHERE version_num = 'p0029_restablecer_totp_admin';

SELECT version_num AS version_final FROM esart.alembic_version;
COMMIT;
