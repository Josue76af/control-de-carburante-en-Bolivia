-- Ejecutar mediante SQLcl/SQL*Plus como CARBURANTES en un esquema aislado de demostración.
WHENEVER SQLERROR EXIT SQL.SQLCODE ROLLBACK
SET DEFINE OFF
SET SERVEROUTPUT ON

DECLARE
    v_count NUMBER;
BEGIN
    IF ASCIISTR('áéíóúñü ÁÉÍÓÚÑÜ') <> '\00E1\00E9\00ED\00F3\00FA\00F1\00FC \00C1\00C9\00CD\00D3\00DA\00D1\00DC' THEN
        RAISE_APPLICATION_ERROR(-20899,'Revise UTF-8 y NLS_LANG antes de cargar la semilla');
    END IF;
    IF SYS_CONTEXT('USERENV','CURRENT_USER')<>'CARBURANTES'
        OR SYS_CONTEXT('USERENV','CON_NAME')<>'FREEPDB1' THEN
        RAISE_APPLICATION_ERROR(-20831,'Conecte al esquema CARBURANTES de demostración en FREEPDB1');
    END IF;
    SELECT COUNT(*) INTO v_count FROM persona WHERE semilla_num IS NULL;
    IF v_count>0 THEN
        RAISE_APPLICATION_ERROR(-20832,'Use un esquema aislado, sin personas ajenas a esta semilla');
    END IF;
    SELECT COUNT(*) INTO v_count FROM vehiculo WHERE semilla_num IS NULL;
    IF v_count>0 THEN RAISE_APPLICATION_ERROR(-20832,'Vehículos ajenos a la semilla'); END IF;
    SELECT COUNT(*) INTO v_count FROM estacion_servicio WHERE semilla_num IS NULL;
    IF v_count>0 THEN
        RAISE_APPLICATION_ERROR(-20833,'Use un esquema aislado, sin estaciones ajenas a esta semilla');
    END IF;
    SELECT COUNT(*) INTO v_count FROM web_schema_version WHERE version_num IN (4,5,6,7,8,9,10);
    IF v_count<>7 THEN
        RAISE_APPLICATION_ERROR(-20834,'Aplique las migraciones 004 a 010 antes de sembrar');
    END IF;
END;
/
@@01_catalogos.sql
@@02_maestros.sql
@@03_historial.sql
@@04_escenarios.sql

COMMIT;
SELECT 'PROPIETARIOS' AS entidad,COUNT(*) AS total FROM persona WHERE semilla_num IS NOT NULL
UNION ALL SELECT 'VEHICULOS',COUNT(*) FROM vehiculo WHERE semilla_num IS NOT NULL
UNION ALL SELECT 'ESTACIONES',COUNT(*) FROM estacion_servicio WHERE semilla_num IS NOT NULL
UNION ALL SELECT 'CARGAS HISTORICAS',COUNT(*) FROM solicitud_carga
 WHERE codigo_operacion LIKE 'SIG-H-%' AND estado='COMPLETADA';
