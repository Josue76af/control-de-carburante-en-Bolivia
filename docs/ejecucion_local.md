# Instalación local

## Demostración inmediata

Requisitos de desarrollo: Python 3.12, Node.js 24 y pnpm 11. Los comandos de ejemplo usan PowerShell. Desde la raíz del repositorio:

```powershell
py -3.12 -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
pnpm --dir frontend install --frozen-lockfile
```

Desde `backend`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn demo_app:app --host 127.0.0.1 --port 8000
```

Desde `frontend`, en otra terminal:

```powershell
pnpm run dev
```

Abra `http://127.0.0.1:5173/` y elija **Ver demostración**. La base de esta vista vive en memoria. El servidor está enlazado a la interfaz local.

## Entorno conectado a Oracle

1. Confirme el nombre de la red Oracle y el servicio `FREEPDB1`. Mantenga el puerto Oracle privado. Para desarrollo con túnel, use `ORACLE_DSN=127.0.0.1:11521/FREEPDB1` si ese es el puerto local reenviado.
2. Copie `.env.example` a `.env` y configure de forma privada `ORACLE_USER=CARBURANTES_API`, `ORACLE_PASSWORD`, `ORACLE_DSN` y `ALLOWED_ORIGIN=http://127.0.0.1:5173`. Configure las credenciales de propietario solo para herramientas de diagnóstico o migración.
3. Conectado como `CARBURANTES`, verifique los 30 objetos de partida y los objetos inválidos. Respalde antes del DDL. La [guía AWS](despliegue-aws.md) detalla respaldo, orden y verificación.
4. En Oracle sintético separado, puede ejecutar `@database/semillas/00_demo_oracle.sql` y luego crear las cuentas con el comando del apartado siguiente.
5. Inicie el backend Oracle desde `backend` y la misma aplicación Vite desde `frontend`.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

La URL `/api/v1/health` permite comprobar disponibilidad de la base. `/api/docs` publica Swagger. Los propietarios usan el CI vinculado y el resto de roles usa el nombre de cuenta. El origen del frontend debe coincidir con `ALLOWED_ORIGIN`, incluido protocolo, host y puerto.

## Cuentas y recuperación

Desde `backend`, con la configuración de administración del **Oracle de demostración**:

```powershell
.\.venv\Scripts\python.exe seed_demo_accounts.py --credentials-out "$env:USERPROFILE\siges-demo-credenciales.csv"
```

El archivo se crea fuera de Git. Si las cuentas ya existen, use el archivo original o gestione el restablecimiento con el propietario del esquema. Para una cuenta individual se puede usar `create_user.py <usuario> <nombre> <rol>`. Propietario requiere `--persona <id>`. Para los perfiles con alcance territorial registre asignaciones vigentes. `--correo` habilita el destinatario de recuperación de la cuenta.

La recuperación requiere un origen HTTPS y SMTP con TLS implícito. Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_SENDER` y, cuando aplique, `SMTP_USER` y `SMTP_PASSWORD`. Los enlaces caducan a los 15 minutos. Active `ORACLE_SIMULATION_ENABLED=true` exclusivamente en la instalación Oracle sintética para usar el POS académico; exige una persona y una estación de demostración.

Para la versión 2 aplique 009 y 010 antes de cargar la semilla nacional. Después ejecute `database/semillas/05_verificar_v2.sql` como propietario. Configure SQL*Plus para AL32UTF8 antes de iniciar el proceso.
