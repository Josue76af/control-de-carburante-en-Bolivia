# Preparación del despliegue en AWS

## Infraestructura

Use la instancia EC2 existente con Amazon Linux y Docker Compose 2.24.4 o posterior. Confirme RAM, CPU, almacenamiento libre, capacidad de I/O y los límites de Oracle Free con la carga de prueba. La arquitectura conserva el contenedor `oracle-free`, la red privada autorizada y el volumen Oracle existente.

Configure el DNS del dominio o subdominio hacia la IP pública de EC2. Permita TCP 80 y 443 desde Internet para redirección, certificados y HTTPS. UDP 443 es opcional para HTTP/3. Limite SSH a los orígenes autorizados y mantenga el puerto 1521 sin exposición pública. Separe los entornos de pruebas, demostración y producción.

## Auditoría, respaldo y migraciones

Consulte `database/00_verificar_30_tablas.sql` en el esquema existente y revise `USER_OBJECTS`, `USER_ERRORS`, `USER_CONSTRAINTS` y `WEB_SCHEMA_VERSION`. La migración 004 exige resolver manualmente cuentas heredadas con varios roles; la 005 exige resolver placas que se duplicarían al normalizar.

Antes de DDL, obtenga un respaldo del esquema con Oracle Data Pump. Cree un directorio Oracle sobre una ruta montada persistente, conceda acceso solo a los administradores que lo necesiten y ejecute `expdp` mediante una cuenta autorizada sobre el servicio `FREEPDB1`, esquema `CARBURANTES`. Guarde el dump y el log fuera del volumen de datos y compruebe su restauración en un ambiente separado con `impdp` y, si procede, `REMAP_SCHEMA`. Valide conteos, llaves y objetos inválidos después de restaurar. La migración incluye DDL que Oracle confirma implícitamente.

Aplique solo migraciones ausentes. En un esquema que ya tiene los cuatro módulos:

1. Ejecute `001_web_auth.sql` y `002_bloqueos_carga.sql` si faltan.
2. Cree `CARBURANTES_API` con contraseña privada mediante el administrador Oracle, y aplique `003_api_grants.sql`.
3. Aplique `004_sesiones_seguras.sql`, `005_integridad_operativa.sql`, `006_inventario_reclamos.sql`, `007_reserva_abastecimiento.sql` y `008_administracion_nacional.sql` como `CARBURANTES`.
4. Verifique procedimiento, triggers y permisos efectivos. Ejecute la suite Oracle desde un esquema sintético separado. Los instaladores de módulos se reservan para esquemas con instalación nueva.

## Compose y HTTPS

Defina `DOMAIN`, `ALLOWED_ORIGIN=https://<dominio>`, `SECURE_COOKIES=true`, `ORACLE_DOCKER_NETWORK` y la contraseña de aplicación en un archivo `.env` protegido del host. La subred web y sus IP fijas son configurables con `WEB_DOCKER_SUBNET`, `FRONTEND_PRIVATE_IP` y `SIGES_PROXY_IP`. Compruebe que no colisionan con redes Docker existentes.

Desde la raíz:

```bash
docker compose -f docker-compose.yml -f deploy/compose.https.yml config --quiet
docker compose -f docker-compose.yml -f deploy/compose.https.yml build
docker compose -f docker-compose.yml -f deploy/compose.https.yml up -d
docker compose -f docker-compose.yml -f deploy/compose.https.yml ps
docker compose -f docker-compose.yml -f deploy/compose.https.yml logs --tail=100 backend proxy
```

Compruebe la página pública con HTTPS, el estado de `/api/v1/health`, sesión y alcance de perfiles. Verifique desde fuera de EC2 que no se publique el puerto Oracle. La configuración normal solamente expone el frontend en `127.0.0.1:8080`; la superposición de HTTPS usa Caddy para exponer 80 y 443 y conserva los certificados en volúmenes.

La configuración HTTPS reemplaza la publicación de puertos del frontend mediante `!reset`. La IP fija del proxy se usa para confiar en los encabezados reenviados desde Caddy. [Reglas de combinación de Docker Compose](https://docs.docker.com/reference/compose-file/merge/) · [Opciones de proxy de confianza de Caddy](https://caddyserver.com/docs/caddyfile/options)

## Estado de la instalación

La configuración no se aplicó a EC2. La verificación de imágenes, red, HTTPS y persistencia en el servidor está pendiente.

Para la V2 use el [procedimiento de respaldo, ensayo, despliegue y recuperación](migracion-v2.md).
