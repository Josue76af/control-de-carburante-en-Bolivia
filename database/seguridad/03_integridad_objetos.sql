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
SELECT table_name,constraint_type,status,validated,COUNT(*) cantidad
FROM user_constraints WHERE constraint_type IN ('P','R','U','C')
GROUP BY table_name,constraint_type,status,validated ORDER BY 1,2,3,4;
SELECT table_name,constraint_name FROM user_constraints
WHERE status<>'ENABLED' OR validated<>'VALIDATED';
SELECT table_name,column_name FROM user_tab_columns WHERE nullable='N' ORDER BY 1,2;
SELECT trigger_name,table_name,status FROM user_triggers ORDER BY 1;
-- La migración 005 limita habilitaciones subvencionadas, no vehículos registrados.
WITH previstos (nombre, estado) AS (
  SELECT 'TRG_VEHICULO_MAX_DOS','DISABLED' FROM dual UNION ALL
  SELECT 'TRG_HABILITACION_LIMITE','ENABLED' FROM dual
)
SELECT p.nombre,p.estado esperado,NVL(t.status,'AUSENTE') observado,
       CASE WHEN t.status=p.estado AND o.status='VALID' THEN 'OK' ELSE 'REVISAR' END resultado
FROM previstos p LEFT JOIN user_triggers t ON t.trigger_name=p.nombre
LEFT JOIN user_objects o ON o.object_name=p.nombre AND o.object_type='TRIGGER';
SELECT object_type,object_name,status FROM user_objects WHERE status<>'VALID';
SELECT object_name,authid FROM user_procedures WHERE object_type='PROCEDURE' ORDER BY 1;
SELECT COUNT(*) vehiculos_huerfanos FROM vehiculo v
WHERE NOT EXISTS (SELECT 1 FROM persona p WHERE p.id_persona=v.id_persona);
SELECT COUNT(*) cargas_huerfanas FROM carga_combustible c
WHERE NOT EXISTS (SELECT 1 FROM solicitud_carga s WHERE s.id_solicitud=c.id_solicitud);
EXIT SUCCESS ROLLBACK
