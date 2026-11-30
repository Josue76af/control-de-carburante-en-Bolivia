-- Oracle SQL Developer / SQLcl / SQL*Plus: ejecutar con F5 como SCRIPT.
-- PREVIO: Modulo 03 instalado en el mismo esquema.
-- Instalar UNA SOLA VEZ: CREATE TABLE no es idempotente.
SET DEFINE OFF;
SET SERVEROUTPUT ON;
WHENEVER SQLERROR EXIT FAILURE ROLLBACK;
@@00_verificar_prerrequisitos_m4.sql
@@tablas/01_alerta.sql
@@tablas/02_historial_alerta.sql
@@tablas/03_bloqueo.sql
@@tablas/04_reclamo.sql
@@tablas/05_auditoria_funcional.sql
PROMPT === MODULO 04: 5 TABLAS CREADAS ===
