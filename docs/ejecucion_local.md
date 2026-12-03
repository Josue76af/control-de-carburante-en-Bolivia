# Ejecución local con Oracle por túnel SSH

## Vista local sin contraseña

La vista local permite recorrer los seis perfiles sin cuentas ni conexión Oracle. Su API genera siempre los mismos 1.000 propietarios, 1.500 vehículos, 20 estaciones y 50.000 cargas a lo largo de seis meses. Los datos viven en memoria y se regeneran al reiniciar el servidor. Las cargas confirmadas en esta vista solo cambian esos datos sintéticos.

En PowerShell, desde `backend`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn demo_app:app --host 127.0.0.1 --port 8000
```

En otra terminal, desde `frontend`:

```powershell
$pnpm = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\bin\fallback\pnpm.cmd'
& $pnpm run dev
```

Abra `http://127.0.0.1:5173/` y elija un perfil. Para probar cargas, seleccione **Operador de estación** y use las placas `SIM-0001` para una carga válida, `SIM-0007` para viaje imposible, `SIM-0008` para bloqueo, `SIM-0009` para vehículo inactivo y `SIM-0010` para cupo subvencionado agotado. La estación 01, manguera M1, sirve gasolina. La estación 03, manguera M1, muestra inventario insuficiente para más de 2 litros. La validación biométrica es una casilla de simulación.

## Conexión posterior con Oracle

La aplicación usa el Oracle existente en EC2. El archivo `.env` local contiene el DSN `127.0.0.1:11521/FREEPDB1` y contraseñas vacías. Complete `ORACLE_PASSWORD` y `ORACLE_ADMIN_PASSWORD` localmente cuando el túnel SSH esté activo. No copie ese archivo a Git. Tras confirmar que el túnel funciona, ejecute `backend/.venv/Scripts/python.exe backend/check_oracle.py` desde la raíz del repositorio para obtener el diagnóstico sin modificar datos.

## Preparación de datos

Conectado como `CARBURANTES` en SQL Developer o SQLcl, primero verifique los 30 objetos del esquema. Después ejecute las migraciones 001 y 002 de `database/app_migrations` si aún no están aplicadas. Los scripts `database/modulo_01/01_cargar_datos_demo.sql`, `database/modulo_02/01_cargar_datos_demo_m2.sql` y `database/modulo_03/02_datos_demo_modulo_03.sql` aportan personas, vehículos, 20 estaciones, precios, inventario y una operación histórica sintética. Revise su estado en Oracle antes de ejecutarlos porque modifican datos. El script de cuentas web requiere esos datos.

Para crear seis cuentas de demostración, ejecute desde `backend`:

```powershell
.\.venv\Scripts\python.exe seed_demo_accounts.py --credentials-out "$env:USERPROFILE\carburantes-demo-credenciales.csv"
```

El archivo de claves se crea fuera del repositorio. El script se detiene si alguna cuenta ya existe. Las contraseñas se generan de forma aleatoria y se guardan como hash Argon2 en Oracle.

## Iniciar servidores

Desde `backend`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Desde `frontend`, en otra terminal:

```powershell
$pnpm = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\bin\fallback\pnpm.cmd'
& $pnpm run dev
```

Abra `http://127.0.0.1:5173/`. La API usa exclusivamente Oracle. Si el túnel se interrumpe, el inicio de sesión y las consultas mostrarán un error hasta recuperar la conexión. La simulación requiere la migración 002. La confirmación sigue bloqueada mientras faltan controles de anomalías y pruebas Oracle.

## Verificación sin Oracle

```powershell
cd frontend
$pnpm = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\bin\fallback\pnpm.cmd'
& $pnpm run build
cd ..\backend
.\.venv\Scripts\python.exe -m pytest -q
```

Las pruebas con conexión simulada comprueban el aislamiento de propietarios, los permisos del operador y la reversión de una simulación. Se necesitan pruebas de integración con Oracle para validar las reglas PL/SQL y los datos reales.
