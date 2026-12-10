WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET SQLBLANKLINES ON
DECLARE
    n NUMBER;
BEGIN
    SELECT COUNT(*) INTO n FROM web_schema_version WHERE version_num=9;
    IF n<>1 THEN RAISE_APPLICATION_ERROR(-20895,'Se requiere la migración 009'); END IF;
    SELECT COUNT(*) INTO n FROM user_tab_columns WHERE table_name='VEHICULO' AND column_name='CILINDRADA_CC';
    IF n=0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE vehiculo ADD (cilindrada_cc NUMBER(6) CHECK (cilindrada_cc>0))';
    END IF;
END;
/
-- Solo el propietario del esquema certifica el origen de una estación.
DECLARE
    n NUMBER;
BEGIN
    SELECT COUNT(*) INTO n FROM user_tab_privs_made WHERE table_name='ESTACION_SERVICIO'
      AND grantee='CARBURANTES_API' AND privilege='INSERT';
    IF n>0 THEN EXECUTE IMMEDIATE 'REVOKE INSERT ON estacion_servicio FROM CARBURANTES_API'; END IF;
END;
/
GRANT INSERT(codigo,nombre,departamento,municipio,direccion,latitud,longitud,estado,responsable,horario,telefono,correo)
  ON estacion_servicio TO CARBURANTES_API;
GRANT SELECT ON movimiento_inventario TO CARBURANTES_API;
-- Especificaciones sintéticas del escenario, no fichas comerciales oficiales.
UPDATE vehiculo SET cilindrada_cc=CASE modelo
    WHEN 'Corolla' THEN 1800 WHEN 'Versa' THEN 1600 WHEN 'Baleno' THEN 1400
    WHEN 'Accent' THEN 1600 WHEN 'Rio' THEN 1400 WHEN 'Logan' THEN 1600 END
 WHERE semilla_num IS NOT NULL AND cilindrada_cc IS NULL;
-- El DDL sobre tablas referenciadas puede invalidar las vistas y el PL/SQL.
BEGIN
    DBMS_UTILITY.COMPILE_SCHEMA(schema=>USER,compile_all=>FALSE);
END;
/
DECLARE
    n NUMBER;
BEGIN
    SELECT COUNT(*) INTO n FROM user_objects WHERE status='INVALID';
    IF n>0 THEN RAISE_APPLICATION_ERROR(-20896,'Revise USER_ERRORS antes de habilitar la aplicación'); END IF;
END;
/
MERGE INTO web_schema_version v USING (SELECT 10 num FROM dual) s ON (v.version_num=s.num)
 WHEN NOT MATCHED THEN INSERT(version_num) VALUES(s.num);
COMMIT;
