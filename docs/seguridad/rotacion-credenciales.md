# Rotación manual de CARBURANTES_API

Solo el responsable autorizado de Oracle y el responsable del despliegue pueden coordinar esta operación. No se ejecuta con el PR. No cambia claves de AWS, del propietario ni de usuarios web.

1. Acordar una ventana de mantenimiento, detener nuevas operaciones desde el procedimiento operativo y esperar el cierre de transacciones. Verificar recuperación disponible y revisar con 02 los límites de bloqueo, caducidad y reutilización. Identificar todos los consumidores de la cuenta.
2. Generar una clave única y aleatoria compatible con la versión y perfil Oracle en un gestor de secretos autorizado. Preparar una versión privada nueva sin sobrescribir la activa. Evitar historial de terminal, trazas, portapapeles compartido y grabaciones. No mostrar `.env`, `docker compose config` ni inspecciones completas.
3. En consola protegida abrir `sqlplus /nolog`, conectar al servicio correcto con `CONNECT administrador_autorizado@FREEPDB1` y responder al diálogo privado. Ejecutar `SHOW CON_NAME` y confirmar identidad de la instancia. Detenerse si no es la instalación prevista. Usar exclusivamente el diálogo sin eco de SQL*Plus.

```sql
PASSWORD CARBURANTES_API
```

4. Confirmar la nueva clave dos veces en el diálogo. Un cambio de contraseña no se revierte con ROLLBACK. Probar una conexión nueva con `CONNECT CARBURANTES_API@FREEPDB1` y ejecutar 04. Ante fallo detener reintentos para evitar bloqueo.
5. Sincronizar `ORACLE_PASSWORD` mediante el gestor o editor privado sin archivos temporales expuestos. Proteger `.env` con propietario de despliegue y modo 600 o 400. Preservar el valor literal según el formato de Compose y evitar variables exportadas antiguas que tengan prioridad. Mantener `ORACLE_USER=CARBURANTES_API`. Nunca pasar la clave por argumentos.
6. Con autorización y desde la raíz del despliegue HTTPS, recrear solo el backend para reemplazar su entorno y pool.

```bash
docker compose -f docker-compose.yml -f deploy/compose.https.yml up -d --no-deps --force-recreate backend
```

7. Confirmar health 200, inicio de sesión autorizado, consulta habitual y cierre. Verificar con el DBA que no persistan pools antiguos. Retirar la versión obsoleta del gestor según política y registrar únicamente fecha, responsables, duración y resultado.

Si falla, mantener la ventana cerrada, revisar servicio, propietario del archivo y versión privada. Si hay duda, emitir otra clave nueva con PASSWORD, volver a sincronizar y recrear el backend. No recuperar una clave comprometida ni relajar el perfil. Ante sospecha de abuso, escalar la revisión de sesiones existentes y auditoría al DBA.
