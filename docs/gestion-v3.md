# SIGES-BO V3 · Gestión de usuarios y propietarios

## Uso y permisos

El administrador central entra a **Usuarios y propietarios** en `/app/gestion` con Oracle habilitado. En Propietarios busque por CI, nombres o apellidos. La ficha incluye vehículos y enlaces a sus detalles. Al registrar un titular conserve los ceros del CI. La edición permite corregir nombres, apellidos, teléfono y correo. Los cambios de estado conservan las referencias históricas.

En Usuarios del sistema elija Nueva cuenta, un nombre de usuario único y uno de los seis roles. El propietario necesita el CI de una persona activa que aún no tiene cuenta y usará ese CI al ingresar. Operador, administrador de estación, supervisor y auditor requieren una estación activa inicial. La ficha muestra sus asignaciones vigentes. La gestión de traslados y de estaciones adicionales sigue el procedimiento de asignaciones existente. El administrador central tiene alcance nacional. El rol, el identificador y el vínculo son fijos tras el alta. Los operadores históricos sin credencial web son de consulta.

La clave nueva requiere de 12 a 256 caracteres. Entréguela por un canal privado. El cambio de contraseña invalida sesiones y enlaces de recuperación. Bloquear o desactivar una persona también revoca sesiones de su cuenta. La reactivación exige ingresar de nuevo y cada estado se comprueba por separado. Solo se admite desactivar un administrador si queda otro activo con credencial web.

## API y transacciones

Todas las rutas bajo `/api/v1/administracion/gestion` exigen ADMIN_CENTRAL. La demo en memoria carece del módulo. Las listas admiten pagina, limite (1–100), buscar, estado y, para usuarios, rol.

| Método | Ruta | Resultado |
|---|---|---|
| GET / POST | /propietarios o /usuarios | Listado paginado o alta |
| GET | /propietarios/{id} | Datos y vehículos |
| GET | /usuarios/{id}/estaciones | Asignaciones vigentes |
| POST | /propietarios/{id} o /usuarios/{id} | Edición de contacto y nombre |
| POST | /propietarios/{id}/estado o /usuarios/{id}/estado | ACTIVO, INACTIVO o BLOQUEADO |
| POST | /usuarios/{id}/clave | Reemplazo con Argon2id |

FastAPI valida los campos, omite valores de entrada en errores de validación y usa el pool existente. El procedimiento con derechos del propietario verifica el resumen de la sesión y el rol en Oracle. Bloquea la fila de versión 12 para serializar escrituras del módulo y proteger el último administrador. La escritura y su evento de AUDITORIA_FUNCIONAL comparten transacción. Un fallo anterior al commit provoca rollback. La 013 concede únicamente EXECUTE al usuario de la API. Los errores 409 identifican duplicados, vínculos repetidos y la protección del último administrador.

## Ensayo y despliegue manual

1. Registrar el commit anterior, guardar el respaldo del esquema y comprobar su restauración en una PDB de ensayo. Usar los directorios y servicios provisionados por el DBA. Verificar versión 12, conteos y objetos inválidos. Construir desde el commit revisado.

```bash
git rev-parse HEAD > ../siges-version-anterior.txt
git fetch origin
git switch --detach "$REVISION_APROBADA"
export NLS_LANG=AMERICAN_AMERICA.AL32UTF8
expdp CARBURANTES@FREEPDB1 schemas=CARBURANTES directory=SIGES_BACKUP dumpfile=antes_013_%U.dmp logfile=antes_013.log
impdp CARBURANTES@PDB_ENSAYO schemas=CARBURANTES directory=SIGES_BACKUP dumpfile=antes_013_%U.dmp logfile=ensayo_013.log
sh deploy/sqlplus-utf8.sh CARBURANTES@PDB_ENSAYO @database/app_migrations/013_gestion_usuarios.sql
```

2. Ejecutar como CARBURANTES las siguientes verificaciones en ensayo y repetir tras aplicar la migración autorizada. Exigir filas 12 y 13, estado VALID, cero errores y permiso EXECUTE.

```sql
SELECT version_num FROM web_schema_version WHERE version_num IN (12,13);
SELECT status FROM user_objects WHERE object_name='PRC_SIGES_GESTION';
SELECT line,text FROM user_errors WHERE name='PRC_SIGES_GESTION';
SELECT privilege FROM user_tab_privs_made WHERE table_name='PRC_SIGES_GESTION' AND grantee='CARBURANTES_API';
```

3. En una copia local de ensayo con un solo administrador activo, 1.000 personas semilla y las cuentas de demostración, configurar ORACLE_DSN en 127.0.0.1, ORACLE_USER=CARBURANTES_API, ORACLE_PASSWORD y SIGES_QA_CUENTAS mediante el entorno privado. Desde backend ejecutar `SIGES_TEST_GESTION=1 python -m pytest -q tests/test_gestion_oracle.py`. La prueba conserva una sola transacción y revierte altas, cambios y auditoría al acabar. Las secuencias pueden avanzar. Validar también en navegador con los seis perfiles. La prueba móvil de gestion.spec.ts usa respuestas interceptadas.

4. Tras validar el ensayo, en la ventana autorizada suspender escrituras, actualizar el respaldo y sustituir el servicio por el de destino. En la raíz del proyecto ejecutar por orden, deteniéndose ante cualquier error.

```bash
docker compose -f docker-compose.yml -f deploy/compose.https.yml config --quiet
docker compose -f docker-compose.yml -f deploy/compose.https.yml build backend frontend
sh deploy/sqlplus-utf8.sh CARBURANTES@FREEPDB1 @database/app_migrations/013_gestion_usuarios.sql
# Repetir los controles SQL antes de iniciar la nueva API.
docker compose -f docker-compose.yml -f deploy/compose.https.yml up -d backend
docker compose -f docker-compose.yml -f deploy/compose.https.yml up -d frontend proxy
curl -fsS "https://${DOMAIN}/api/v1/health"
```

5. Probar sesión, listados y permisos antes de reabrir la operación. El DDL de Oracle hace commit implícito. Si falla la compilación, revisar USER_ERRORS y repetir la 013 corregida. Si falla la aplicación, volver con `git switch --detach "$(cat ../siges-version-anterior.txt)"`, reconstruir y levantar los servicios de la versión anterior. El procedimiento adicional es compatible con el código previo. Para deshabilitarlo, el propietario puede ejecutar `REVOKE EXECUTE ON prc_siges_gestion FROM CARBURANTES_API`. Para recuperar datos, restaurar el respaldo en una PDB separada, conciliar escrituras posteriores y validar antes de cambiar el DSN. Evitar sobrescribir la base operativa.

## Mil usuarios en el laboratorio

Los conteos informados de 1.000 personas y 26 usuarios representan entidades diferentes. Con 26 filas en USUARIO_SISTEMA faltan 974 para llegar a 1.000 registros. Los operadores históricos inactivos cuentan como registros. El número de cuentas utilizables puede ser inferior. Verificar con `SELECT estado, COUNT(*) FROM usuario_sistema GROUP BY estado` y comprobar aparte los vínculos y credenciales de acceso.

El generador independiente usa las variables privadas de seed_demo_accounts.py y el esquema CARBURANTES. El primer comando solo informa. El segundo requiere autorización y una copia aislada. Ejecutarlo en mantenimiento porque la generación de hashes puede tardar y mantiene el bloqueo administrativo. En Windows usar una carpeta privada con permisos exclusivos.

```bash
cd backend
python seed_owner_accounts.py
mkdir -m 700 "$HOME/siges-privado"
python seed_owner_accounts.py --apply --credentials-out "$HOME/siges-privado/propietarios.csv"
```

Se omiten propietarios vinculados, inactivos o con nombres de usuario ocupados. Cada nueva cuenta recibe una clave aleatoria y el CSV usa el CI como identificador de ingreso. El archivo se crea de forma exclusiva antes del commit. Si se interrumpe la ejecución, confirmar las altas en Oracle antes de distribuir el archivo. Una segunda simulación calcula únicamente el déficit restante. El generador se mantiene fuera de la migración y del despliegue.
