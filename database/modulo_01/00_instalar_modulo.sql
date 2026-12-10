SET SQLBLANKLINES ON
-- MODULO 01: rutas corregidas para layout actual Tablas-BD/.
-- Ejecutar con F5 una sola vez en esquema vacio.
SET DEFINE OFF;
WHENEVER SQLERROR EXIT FAILURE ROLLBACK;
@@Tablas-BD/01_tipo_combustible.sql
@@Tablas-BD/02_persona.sql
@@Tablas-BD/03_politica_subvencion.sql
@@Tablas-BD/04_vehiculo.sql
@@Tablas-BD/05_biometria.sql
@@Tablas-BD/06_cupo_semanal.sql
@@Tablas-BD/07_habilitacion_vehiculo.sql
PROMPT === MODULO 01 CREADO ===
