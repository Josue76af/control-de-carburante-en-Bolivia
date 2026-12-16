-- SQL*Plus, sesión nueva. Ejecutar como CARBURANTES o CARBURANTES_API.
WHENEVER OSERROR EXIT FAILURE ROLLBACK
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET DEFINE OFF
SET VERIFY OFF
SET ECHO OFF
SET LINESIZE 220
SET PAGESIZE 100
SET SERVEROUTPUT ON
BEGIN
  IF SYS_CONTEXT('USERENV','CON_NAME') <> 'SIGES_ENSAYO'
     OR SYS_CONTEXT('USERENV','SESSION_USER') <> SYS_CONTEXT('USERENV','CURRENT_SCHEMA')
     OR USER NOT IN ('CARBURANTES','CARBURANTES_API') THEN
    RAISE_APPLICATION_ERROR(-20000,'Revise la PDB y el usuario de la sesión');
  END IF;
END;
/
-- Exclusivamente en una copia desechable. La rama API no hace DML.
DECLARE
  n NUMBER;
  PROCEDURE rechazo(sentencia VARCHAR2, codigo NUMBER) IS
  BEGIN
    SAVEPOINT ensayo;
    BEGIN
      EXECUTE IMMEDIATE sentencia;
      RAISE_APPLICATION_ERROR(-20002,'Se aceptó un cambio inconsistente');
    EXCEPTION WHEN OTHERS THEN
      IF SQLCODE<>codigo THEN RAISE; END IF;
    END;
    ROLLBACK TO ensayo;
    DBMS_OUTPUT.PUT_LINE('Rechazo esperado '||codigo);
  END;
BEGIN
  IF USER='CARBURANTES_API' THEN
    -- SELECT sin filas. No cambia datos ni requiere permisos de catálogo.
    BEGIN
      EXECUTE IMMEDIATE 'SELECT COUNT(*) FROM sys.dba_users WHERE 1=0' INTO n;
      RAISE_APPLICATION_ERROR(-20003,'La API puede leer el catálogo administrativo');
    EXCEPTION WHEN OTHERS THEN
      IF SQLCODE NOT IN (-942,-1031) THEN RAISE; END IF;
      DBMS_OUTPUT.PUT_LINE('Lectura administrativa denegada');
    END;
  ELSE
    SELECT COUNT(*) INTO n FROM persona;
    IF n<2 THEN RAISE_APPLICATION_ERROR(-20004,'Se requieren dos personas sintéticas'); END IF;
    rechazo('UPDATE persona SET ci=NULL WHERE ROWNUM=1',-1407);
    rechazo('UPDATE persona SET estado=''INVALIDO'' WHERE ROWNUM=1',-2290);
    rechazo('UPDATE persona SET ci=(SELECT MIN(ci) FROM persona)
             WHERE id_persona=(SELECT id_persona FROM persona WHERE ci=(SELECT MAX(ci) FROM persona))',-1);
    rechazo('INSERT INTO persona(id_persona,ci,nombres,apellidos)
             SELECT MIN(id_persona),''ENSAYO_PK_36'',''Caso'',''Prueba'' FROM persona',-1);
    rechazo('UPDATE vehiculo SET id_persona=-1 WHERE ROWNUM=1',-2291);
  END IF;
  ROLLBACK;
EXCEPTION WHEN OTHERS THEN
  ROLLBACK;
  RAISE_APPLICATION_ERROR(-20005,'Prueba inconclusa. Código '||SQLCODE);
END;
/
EXIT SUCCESS ROLLBACK
