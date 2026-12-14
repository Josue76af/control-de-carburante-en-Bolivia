# Actualización de SIGES-BO

## Respaldo y ensayo

Use una ventana de mantenimiento. Detenga las escrituras y confirme que el respaldo Data Pump puede restaurarse en otra PDB con el mismo nombre de esquema. Los nombres de directorio y servicio siguientes corresponden a objetos que el DBA debe haber provisionado. Las herramientas solicitan la contraseña o usan Oracle Wallet.

```bash
git fetch origin
git rev-parse HEAD > version-anterior.txt
docker compose -f docker-compose.yml -f deploy/compose.https.yml stop backend
expdp CARBURANTES@FREEPDB1 schemas=CARBURANTES directory=SIGES_BACKUP dumpfile=siges_antes_v2_%U.dmp logfile=siges_antes_v2.log
impdp CARBURANTES@PDB_ENSAYO schemas=CARBURANTES directory=SIGES_BACKUP dumpfile=siges_antes_v2_%U.dmp logfile=siges_ensayo.log
```

Conserve el dump, las credenciales vigentes y el archivo de versión en almacenamiento privado. Compruebe la versión 008, el juego de caracteres y los conteos de personas, vehículos, solicitudes, cargas, detalles, movimientos, reclamos, alertas y auditoría en origen y ensayo. La migración 009 comprueba el esquema propietario y el transporte del carácter ñ antes del DDL.

## Aplicación sobre una copia y posterior actualización autorizada

Desde el checkout revisado, ejecute como propietario. En Windows use `$env:NLS_LANG='AMERICAN_AMERICA.AL32UTF8'` antes de iniciar SQL*Plus. En Linux:

```bash
sh deploy/sqlplus-utf8.sh CARBURANTES@PDB_ENSAYO @database/app_migrations/009_identidad_semilla.sql
sh deploy/sqlplus-utf8.sh CARBURANTES@PDB_ENSAYO @database/app_migrations/010_contexto_vehicular.sql
sh deploy/sqlplus-utf8.sh CARBURANTES@PDB_ENSAYO @database/app_migrations/011_textos_inventario.sql
sh deploy/sqlplus-utf8.sh CARBURANTES@PDB_ENSAYO @database/app_migrations/012_textos_semilla.sql
```

La correspondencia usa el ordinal de la semilla. El propietario 1 pasa de DEMO-SIG-0001 a 00000001. El vehículo 1 pasa de DS-0001 a 0001BOL y su RFID pasa de DEMO-RFID-0001 a 00000001. El RFID utiliza la representación hexadecimal del ordinal. Los registros nuevos de la semilla guardan SEMILLA_NUM. Los IDs y las referencias a cuentas se mantienen. La recuperación de texto usa el catálogo original y evidencia de procedencia. Las identidades ajenas a esa semilla conservan sus identificadores. Para iniciar sesión el propietario utiliza el nuevo CI y su contraseña anterior.

La 009 puede retomarse tras el DDL parcial. Cada ALTER se confirma implícitamente. Una colisión de claves provoca la reversión de la fase de datos. Investigue registros rechazados antes de reintentar. La 010 incorpora la cilindrada académica y permisos por columna para crear estaciones. No regenere cuentas al actualizar una instalación existente.

```sql
SELECT version_num FROM web_schema_version ORDER BY version_num;
SELECT COUNT(*) propietarios FROM persona WHERE semilla_num IS NOT NULL;
SELECT COUNT(*) vehiculos FROM vehiculo WHERE semilla_num IS NOT NULL;
SELECT COUNT(*) historial FROM solicitud_carga WHERE codigo_operacion LIKE 'SIG-H-%';
SELECT object_name,object_type FROM user_objects WHERE status='INVALID';
SELECT table_name,constraint_name FROM user_constraints WHERE status<>'ENABLED';
SELECT COUNT(*) huerfanas FROM carga_combustible c WHERE NOT EXISTS
 (SELECT 1 FROM solicitud_carga s WHERE s.id_solicitud=c.id_solicitud);
```

En una instalación nueva aplique los módulos 01–04, las migraciones 001–012 con sus respectivos usuarios y después `database/semillas/00_demo_oracle.sql` en el esquema aislado de demostración. Cree las cuentas con `backend/seed_demo_accounts.py --credentials-out <ruta-privada-fuera-del-repo>`. La contraseña de Oracle y la de las cuentas nunca se versionan.

## AWS y recuperación

Después de aprobar el ensayo, use el commit revisado y sustituya PDB_ENSAYO por el servicio autorizado para aplicar únicamente migraciones ausentes. Los comandos para actualizar la aplicación son:

```bash
git switch --detach "$REVISION_APROBADA"
docker compose -f docker-compose.yml -f deploy/compose.https.yml config --quiet
docker compose -f docker-compose.yml -f deploy/compose.https.yml build
docker compose -f docker-compose.yml -f deploy/compose.https.yml up -d
docker compose -f docker-compose.yml -f deploy/compose.https.yml ps
curl -fsS "https://${DOMAIN}/api/v1/health"
```

Si falla la aceptación, mantenga las escrituras suspendidas. Restaure el dump en una PDB separada, verifique los conteos y las referencias, configure ORACLE_DSN hacia esa copia y vuelva al commit guardado con `git switch --detach "$(cat version-anterior.txt)"`. Reconstruya y levante Compose, pruebe el ingreso y el POS en la copia aprobada antes de reabrir. Si hubo operaciones posteriores al respaldo, reconcilie esas operaciones primero.

La 012 repara etiquetas dañadas que coinciden con los textos y registros de la semilla original. Ejecute también `@database/semillas/06_revisar_textos.sql` como propietario para identificar por tabla y columna los valores pendientes. Revise las coincidencias contra la fuente original antes de modificar texto libre o auditorías.
