-- SQL*Plus, sesión nueva. Ejecutar como DBA autorizado con lectura del catálogo de la PDB.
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
     OR USER IN ('CARBURANTES','CARBURANTES_API') THEN
    RAISE_APPLICATION_ERROR(-20000,'Revise la PDB y el usuario de la sesión');
  END IF;
END;
/
SET TRANSACTION READ ONLY;
SELECT account_status,COUNT(*) cuentas FROM dba_users GROUP BY account_status;
SELECT username,account_status,profile,expiry_date,authentication_type FROM dba_users
WHERE username IN ('SYS','SYSTEM','CARBURANTES','CARBURANTES_API');
SELECT COUNT(*) cuentas_con_clave_predeterminada FROM dba_users_with_defpwd;
SELECT profile,resource_name,limit FROM dba_profiles WHERE resource_type='PASSWORD'
AND profile IN (SELECT profile FROM dba_users WHERE username IN ('SYS','SYSTEM','CARBURANTES','CARBURANTES_API')
UNION SELECT 'DEFAULT' FROM dual) ORDER BY 1,2;
SELECT grantee,granted_role,admin_option,default_role,LEVEL profundidad FROM dba_role_privs
START WITH grantee IN ('SYS','SYSTEM','CARBURANTES','CARBURANTES_API','PUBLIC')
CONNECT BY NOCYCLE PRIOR granted_role=grantee;
SELECT grantee,privilege,admin_option FROM dba_sys_privs
WHERE grantee IN ('SYS','SYSTEM','CARBURANTES') ORDER BY 1,2;
-- Incluir roles no predeterminados, que SESSION_PRIVS puede omitir.
WITH alcance AS (
 SELECT 'CARBURANTES_API' nombre FROM dual UNION SELECT 'PUBLIC' FROM dual
 UNION SELECT granted_role FROM dba_role_privs
 START WITH grantee IN ('CARBURANTES_API','PUBLIC') CONNECT BY NOCYCLE PRIOR granted_role=grantee)
SELECT grantee,privilege,admin_option FROM dba_sys_privs
WHERE grantee IN (SELECT nombre FROM alcance) ORDER BY 1,2,3;
WITH alcance AS (
 SELECT 'CARBURANTES_API' nombre FROM dual UNION SELECT 'PUBLIC' FROM dual
 UNION SELECT granted_role FROM dba_role_privs
 START WITH grantee IN ('CARBURANTES_API','PUBLIC') CONNECT BY NOCYCLE PRIOR granted_role=grantee)
SELECT grantee,owner,table_name,privilege,grantable FROM dba_tab_privs
WHERE grantee IN (SELECT nombre FROM alcance) AND (owner='CARBURANTES' OR grantee<>'PUBLIC') ORDER BY 1,2,3;
WITH alcance AS (
 SELECT 'CARBURANTES_API' nombre FROM dual UNION SELECT 'PUBLIC' FROM dual
 UNION SELECT granted_role FROM dba_role_privs
 START WITH grantee IN ('CARBURANTES_API','PUBLIC') CONNECT BY NOCYCLE PRIOR granted_role=grantee)
SELECT grantee,owner,table_name,column_name,privilege,grantable FROM dba_col_privs
WHERE grantee IN (SELECT nombre FROM alcance) AND (owner='CARBURANTES' OR grantee<>'PUBLIC') ORDER BY 1,2,3;
EXIT SUCCESS ROLLBACK
