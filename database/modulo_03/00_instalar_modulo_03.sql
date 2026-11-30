-- Ejecutar desde SQL Developer F5 o SQLcl en esquema con M1 y M2 creados.
-- NO repetir CREATE TABLE sobre el mismo esquema.
SET DEFINE OFF;
SET SERVEROUTPUT ON;
WHENEVER SQLERROR EXIT SQL.SQLCODE ROLLBACK;
@@00_verificar_prerrequisitos_m3.sql
@@tablas/01_solicitud_carga.sql
@@tablas/02_validacion_carga.sql
@@tablas/03_carga_combustible.sql
@@tablas/04_detalle_carga.sql
@@tablas/05_movimiento_inventario.sql
@@tablas/06_medicion_inventario.sql
@@plsql/01_procedimiento_carga.sql
@@plsql/02_vistas_modulo_03.sql
@@plsql/03_trigger_movimientos.sql
PROMPT === MODULO 03: 6 TABLAS + PROCEDIMIENTO + VISTAS + TRIGGER ===
