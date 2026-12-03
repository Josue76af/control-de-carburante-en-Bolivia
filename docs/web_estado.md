# Implementación web y estado de verificación

## Diagnóstico del repositorio

El repositorio revisado contiene los cuatro módulos SQL originales y no contiene backend ni frontend. La rama de trabajo se creó desde `feature/modulo-04`, que incluye las tablas de alertas, bloqueos y auditoría. Hay un archivo previo sin seguimiento `database/00_verificar_30_tablas.sql`, que se dejó intacto. No se encontró `carburantes-web-mvp` en el espacio de trabajo.

El procedimiento `PRC_M3_REGISTRAR_CARGA` ya gestiona propiedad del vehículo, capacidad nominal, compatibilidad, estado de estación y equipos, asignación de operador, cupo compartido por persona, tarifas, inventario y transacción sin `COMMIT`. La migración 002 añade bloqueos vigentes. Faltan todavía los controles de viaje imposible, consumo anormal, capacidad acumulada en 24 horas y frecuencia sospechosa. El backend exige una futura versión 3 del esquema para confirmar una carga y devuelve HTTP 503 hasta que esos controles y sus pruebas existan. La simulación puede probarse con la migración 002.

## Instalación en Oracle

Antes de aplicar migraciones, ejecutar `database/00_verificar_30_tablas.sql` y consultar `USER_OBJECTS`, `USER_ERRORS` y restricciones en el esquema real. Hacer copia de seguridad y comprobar volúmenes de la instalación EC2 existente. No se ha tenido acceso a Oracle para completar esa inspección.

Conectado como `CARBURANTES` y tras instalar los módulos 01 a 04, ejecutar en SQLcl o SQL*Plus desde la raíz del repositorio:

```sql
@database/app_migrations/001_web_auth.sql
@database/app_migrations/002_bloqueos_carga.sql
```

Crear `CARBURANTES_API` con contraseña segura mediante un administrador Oracle y ejecutar `database/app_migrations/003_api_grants.sql`. La API usa ese usuario con permisos de lectura, ejecución del procedimiento e inserción de auditoría. Las cuentas web se administran conectando `create_user.py` como `CARBURANTES`, nunca mediante la cuenta de la API. Las migraciones 001 y 002 tienen archivos de reversión, que deben aplicarse en orden inverso y solo después de respaldar y revisar el estado.

## Ejecución local en Windows

Instalar Python 3.12 y Node 24. Copiar `.env.example` a `.env` y reemplazar secretos, DSN y red Oracle. La base Oracle debe estar accesible desde la máquina. En PowerShell:

```powershell
cd C:\Proyecto_TBD\control-de-carburante-en-Bolivia\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

En otra terminal:

```powershell
cd C:\Proyecto_TBD\control-de-carburante-en-Bolivia\frontend
npm install
npm run dev
```

Vite sirve en `http://localhost:5173` y dirige `/api` a `localhost:8000`. La ruta de prueba integrada es Docker Compose, que sirve frontend y API bajo el mismo origen.

Para crear cuentas, desde `backend` con `ORACLE_ADMIN_USER`, `ORACLE_ADMIN_PASSWORD` y `ORACLE_DSN` configurados, ejecutar `python create_user.py <usuario> <nombre> <rol>`. Añadir `--persona <ID>` únicamente para `PROPIETARIO`. La contraseña se ingresa sin eco y se almacena como Argon2. Para operadores, crear su asignación a estación con vigencia en Oracle antes de probar cargas. Las credenciales de demostración se generan y guardan fuera del repositorio.

## Amazon Linux 2023

Copiar el repositorio a la instancia existente después de verificar backups, red y contenedor Oracle. Configurar `.env` en el host, sin introducirlo en Git. Identificar la red Docker privada existente de Oracle y usar su nombre en `ORACLE_DOCKER_NETWORK`. Conectar el contenedor `oracle-free` a esa red solo si todavía no pertenece a ella. Ejecutar:

```bash
docker compose --env-file .env -f deploy/compose.web.yml build
docker compose --env-file .env -f deploy/compose.web.yml up -d
docker compose --env-file .env -f deploy/compose.web.yml ps
docker compose --env-file .env -f deploy/compose.web.yml logs --tail=100 backend
```

El servicio web queda enlazado a `127.0.0.1:8080` en el host. Para HTTPS público, asignar un dominio o subdominio a la IP pública, abrir 80 y 443 en el grupo de seguridad y colocar Caddy en el host con `reverse_proxy 127.0.0.1:8080`. Establecer `SECURE_COOKIES=true` y `ALLOWED_ORIGIN=https://<dominio>` en `.env`. Comprobar que 1521 solo esté accesible por la red privada. No se ha creado una URL pública.

## Comprobaciones pendientes

En este equipo se localizaron Python 3.12 y pnpm dentro del runtime de Codex. Se instalaron las dependencias en `backend/.venv` y `frontend/node_modules`. La compilación del frontend terminó correctamente y tres pruebas de API con una conexión simulada pasaron. El servidor Vite respondió HTTP 200 en `http://127.0.0.1:5173/`.

La conexión Oracle sigue sin probarse por instrucción del usuario. El túnel SSH todavía no está activo. El archivo `.env` local ya tiene `127.0.0.1:11521/FREEPDB1`, un secreto de sesión generado y contraseñas Oracle vacías. El usuario debe completar las contraseñas en ese archivo cuando el túnel esté disponible. No se ejecutaron migraciones ni pruebas de integración contra Oracle. Deben comprobarse las 30 tablas instaladas, compilación de la migración 002, permisos de los seis roles, aislamiento de propietarios en Oracle, persistencia y reversión de simulación, reinicio de contenedores y acceso HTTPS. Los nueve KPI, reportes, semillas masivas y varias pantallas de administración siguen pendientes.
