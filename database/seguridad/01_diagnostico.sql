-- SQL*Plus, sesión nueva. Ejecutar como CARBURANTES.
WHENEVER OSERROR EXIT FAILURE ROLLBACK
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET DEFINE OFF
SET VERIFY OFF
SET ECHO OFF
SET LINESIZE 220
SET PAGESIZE 100
SET SERVEROUTPUT ON
BEGIN
  IF SYS_CONTEXT('USERENV','CON_NAME') NOT IN ('FREEPDB1','SIGES_ENSAYO')
     OR SYS_CONTEXT('USERENV','SESSION_USER') <> SYS_CONTEXT('USERENV','CURRENT_SCHEMA')
     OR USER NOT IN ('CARBURANTES') THEN
    RAISE_APPLICATION_ERROR(-20000,'Revise la PDB y el usuario de la sesión');
  END IF;
END;
/
SET TRANSACTION READ ONLY;
SELECT SYS_CONTEXT('USERENV','CON_NAME') pdb, SYSTIMESTAMP instante FROM dual;
-- Solo el componente de base de datos informa VERSION_FULL, también en Oracle AI Database.
SELECT product, version_full FROM product_component_version WHERE version_full IS NOT NULL;
-- 003 otorga permisos y no registra una versión. Contrastar con 02 y 04.
SELECT version_num FROM web_schema_version ORDER BY version_num;
SELECT u.estado, NVL(r.nombre,'SIN ROL') rol_web, COUNT(*) asignaciones
FROM usuario_sistema u LEFT JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
LEFT JOIN rol r ON r.id_rol=ur.id_rol GROUP BY u.estado,r.nombre;
SELECT COUNT(*) cuentas_sin_rol_unico FROM (
 SELECT u.id_usuario FROM usuario_sistema u LEFT JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
 GROUP BY u.id_usuario HAVING COUNT(ur.id_rol)<>1);
SELECT accion,objeto,COUNT(*) eventos FROM auditoria_funcional GROUP BY accion,objeto ORDER BY 1,2;
SELECT 'PERSONA' tabla,COUNT(*) filas FROM persona
UNION ALL SELECT 'VEHICULO',COUNT(*) FROM vehiculo
UNION ALL SELECT 'ESTACION_SERVICIO',COUNT(*) FROM estacion_servicio
UNION ALL SELECT 'CUPO_SEMANAL',COUNT(*) FROM cupo_semanal
UNION ALL SELECT 'CARGA_COMBUSTIBLE',COUNT(*) FROM carga_combustible
UNION ALL SELECT 'SOLICITUD_CARGA',COUNT(*) FROM solicitud_carga
UNION ALL SELECT 'USUARIO_SISTEMA',COUNT(*) FROM usuario_sistema
UNION ALL SELECT 'AUDITORIA_FUNCIONAL',COUNT(*) FROM auditoria_funcional;
EXIT SUCCESS ROLLBACK
