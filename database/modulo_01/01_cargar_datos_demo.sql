-- M01: un unico script sintetico compatible con el DDL actual (Tablas-BD).
-- Ejecutar con F5 tras 00_instalar_modulo.sql. Reejecutable por claves DEMO.
SET DEFINE OFF;
SET SERVEROUTPUT ON;
WHENEVER SQLERROR EXIT FAILURE ROLLBACK;
@@datos_demo/01_datos_demo_m1.sql
PROMPT === DATOS DEMO M01: OK ===
