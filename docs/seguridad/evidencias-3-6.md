# Evidencias y verificación 3.6

## Registro local del 16 de diciembre de 2026

| Prueba | Resultado | Alcance |
|---|---|---|
| Backend Python 3.12, pytest | 52 aprobadas, 13 omitidas | API local y dobles de Oracle, incluido rollback ante error de integridad. Advertencia de obsolescencia del cliente httpx para Starlette TestClient |
| Compilación del frontend | Correcta | TypeScript y Vite. Advertencias de empaquetado sin fallo |
| Playwright, Chrome y demo en memoria | 19 aprobadas, 6 omitidas | Seis perfiles, POS sintético, indicadores, vistas móviles, limpieza del fragmento y PWA. Sin Oracle |
| pip-audit | 14 avisos iniciales en Starlette. Después, 32 dependencias revisadas sin avisos reportados | requirements.txt, sin evaluar la imagen base |
| pnpm 11.25.0 audit | 0 avisos bajos, moderados, altos o críticos | Lockfile del frontend |
| Inspección estática y bash -n | Sintaxis Bash correcta y revisión manual del código y permisos declarados | Sin ejecución del script Linux, SQL*Plus, Caddy ni Docker |

No había escucha Oracle local observada en 1521 ni 15529. Las 19 omisiones requieren integración Oracle. No se modificaron cuentas, volúmenes, migraciones, reglas de red ni datos. La demo no sustituye una prueba del sistema desplegado.

### Reproducción local

En backend con Python 3.12 y sin variables de integración Oracle, ejecutar `uv run --with-requirements requirements.txt --with pytest --with httpx python -m pytest -q` y `uvx pip-audit -r requirements.txt`. En frontend con dependencias instaladas desde el lockfile, usar `npm run build` y `npx --yes pnpm@11.25.0 audit`. Para la demo, usar terminales independientes sin datos reales.

```bash
# backend
uv run --with-requirements requirements.txt python -m uvicorn demo_app:app --host 127.0.0.1 --port 8106 --no-access-log
# frontend
SIGES_API_URL=http://127.0.0.1:8106 node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 5207 --strictPort
# frontend con Chrome instalado
SIGES_E2E_URL=http://127.0.0.1:5207 SIGES_PWA_URL=http://127.0.0.1:5207 SIGES_E2E_BROWSER=chrome npx playwright test --workers=1
```

`test_seguridad.py` verifica ausencia de sesión, descarte de sesiones revocadas, logout, límites, flags de cookies, rol, tanque fuera de asignación, titular, búsqueda con apóstrofo y orden no permitido, origen, errores sin eco y permiso Oracle insuficiente simulado. Los dobles comprueban predicados y respuestas, no prueban que Oracle los ejecute.

## Hallazgos de AWS del PR #16

El equipo informó los hallazgos en Oracle AI Database 26ai Free 23.26.4. Falta repetir la comprobación en la instancia.

Tras las correcciones, pytest registró 57 pruebas aprobadas y 13 omitidas, incluidas cinco comprobaciones estáticas nuevas en `backend/tests/test_hardening_aws.py`. Desde la raíz, `bash deploy/seguridad/test-verificador.sh` pasó nueve casos de propietario y seis de publicación simulada. También pasó `bash -n deploy/seguridad/verificar-infraestructura.sh`. Estas pruebas no usan sudo real ni ejecutan SQL, Docker o solicitudes de red.

- **01**. El filtro por el nombre antiguo omitía Oracle AI Database. [PRODUCT_COMPONENT_VERSION](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/PRODUCT_COMPONENT_VERSION.html) informa VERSION_FULL para el componente de base de datos. Esperar una fila con producto y versión completa. Cero filas exige revisión.
- **003**. [003_api_grants.sql](../../database/app_migrations/003_api_grants.sql) solo concede permisos. Incluye SELECT sobre WEB_SCHEMA_VERSION, sin insertar una versión. Para 001–013 se esperan 1, 2 y 4 a 13. No insertar un 3 ni repetir permisos por ese salto. Verificar su efecto con 02 y 04, considerando las modificaciones posteriores.
- **005**. [005_integridad_operativa.sql](../../database/app_migrations/005_integridad_operativa.sql) deshabilita intencionalmente TRG_VEHICULO_MAX_DOS. Una persona puede registrar más de dos vehículos. TRG_HABILITACION_LIMITE aplica el máximo vigente de POLITICA_SUBVENCION a las habilitaciones simultáneas. En 03 deben figurar ambos objetos válidos, el primero DISABLED y el segundo ENABLED. Revisar ausencias, estados inesperados y cualquier otro trigger deshabilitado. No reactivar el límite anterior.
- **04**. [ALL_COL_PRIVS](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/ALL_COL_PRIVS.html) y [ALL_TAB_PRIVS](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/ALL_TAB_PRIVS.html) usan TABLE_SCHEMA. En 02 se mantiene OWNER en [DBA_COL_PRIVS](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/DBA_COL_PRIVS.html) y [DBA_TAB_PRIVS](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/DBA_TAB_PRIVS.html). Confirmar que 04 termina sin errores de identificador ni desviaciones, sin ampliar permisos.
- **Archivo privado**. Bajo sudo el UID efectivo es 0. Se admite también al invocador identificado por SUDO_UID numérico únicamente cuando se ejecuta como root. Sin sudo se mantiene la regla de root o usuario efectivo. El archivo debe ser regular, sin enlace simbólico y de modo 400 o 600.

## Oracle pendiente

Desde la raíz, usar una sesión SQL*Plus nueva por cada archivo, con `sqlplus /nolog`, `CONNECT usuario@servicio` y contraseña por diálogo privado. Confirmar instancia y `SHOW CON_NAME`. Ejecutar con `@database/seguridad/nombre.sql`. Cada archivo sale con rollback. No conceder permisos para resolver un error de diagnóstico.

| Archivo | Sesión | Criterio de aceptación |
|---|---|---|
| 01_diagnostico.sql | CARBURANTES | Producto y versión visibles, versiones 1, 2 y 4–13, seis perfiles revisados por estado y cero cuentas sin rol único. Comparar conteos con la referencia del entorno |
| 02_usuarios_roles_privilegios.sql | DBA autorizado en la PDB | Comprobar identidad, bloqueo, caducidad, cuentas predeterminadas, perfil efectivo incluyendo DEFAULT, intentos, verificación de clave, reutilización y bloqueo. Seguir jerarquía completa de API y PUBLIC. Revisar cualquier rol, permiso global extra, ADMIN OPTION o GRANTABLE |
| 03_integridad_objetos.sql | CARBURANTES | Comparar con DDL para detectar objetos ausentes, verificar PK, FK, UNIQUE, CHECK, NOT NULL, estados de triggers según 005, procedimientos previstos con DEFINER y cero inválidos o huérfanos |
| 04_verificacion_api.sql | CARBURANTES_API | Sin desviaciones de permisos respecto de migraciones ni roles extra. Contrastar con 02 para incluir roles inactivos y privilegios indirectos |
| 05_pruebas_negativas.sql | Dos sesiones, CARBURANTES_API y CARBURANTES | Solo en SIGES_ENSAYO independiente con datos sintéticos. Denegación de lectura administrativa y rechazos de NOT NULL, CHECK, UNIQUE, PK y FK. Comparar 01 y 03 antes y después. Cualquier código inesperado requiere investigación |

Para SEG-08 comparar totales por acción y objeto de 01 antes y después de un flujo autorizado en ensayo. Verificar login, logout, alta o edición de cuenta por gestión, registro de operación y recuperación mediante cuentas de prueba. Confirmar actor, rol y tiempo bajo acceso restringido sin copiar contenido de filas. Enlazar por separado el PR de Lorena y su evidencia de auditoría nativa tras aprobación.

## EC2 y AWS pendientes

1. Con acceso autorizado, desde la raíz de EC2, ejecutar `bash deploy/seguridad/verificar-infraestructura.sh dominio.real` usando el FQDN público de SIGES-BO. No activar trazas. El script compara sockets TCP/UDP y publicaciones efectivas del daemon local, incluso puertos remapeados. Revisa permisos de .env, certificado con la CA del sistema, presencia de cabeceras y health. Código 1 exige revisión y 2 indica verificación incompleta. El 0 solo cubre las comprobaciones locales.
2. Contrastar con la consola la pertenencia de cada contenedor a las redes. Backend comparte la red Oracle privada y la web. Frontend y proxy no deben acceder a la red Oracle. Revisar también redes externas, interfaces IPv6, modos host, enrutamiento directo y balanceadores. Oracle 1521 y API 8000 no deben exponerse ni con puertos alternativos. No otorgar acceso al socket Docker para esta prueba.
3. Revisar **todos** los Security Groups de las interfaces y sus reglas combinadas, incluidos rangos, todos los protocolos, IPv4 e IPv6. SSH 22 solo desde IP o red administrativa autorizada, nunca universal. Público únicamente TCP 80 para redirección y TCP 443 para HTTPS, UDP 443 si se usa HTTP/3. Contrastar firewall y rutas. No cambiar reglas automáticamente.
4. Confirmar la [publicación exclusiva en 127.0.0.1 y el túnel SSH](../despliegue-aws.md#oracle-solo-en-127001-y-acceso-por-ssh). Verificar por separado que exista el enlace esperado. El script alerta ante publicaciones indebidas, pero su ausencia no demuestra que el túnel funcione. Preservar el volumen existente.
5. En navegador comprobar redirección HTTP, cadena TLS, dominio y vencimiento. Verificar HSTS, CSP de la SPA, DENY, nosniff, política de referencias y permisos, no-store de API y atributos de cookie sin copiar sus valores. Confirmar que no se almacenan respuestas privadas sin conexión y que el mapa funciona. Probar roles y POS con datos de ensayo.
6. En EC2 identificar el volumen que contiene los datos Oracle, raíz, copias y snapshots. Comprobar estado de cifrado y acceso a la clave en cada uno, permisos del almacén de copias y aislamiento respecto a la instancia. El ajuste predeterminado de la cuenta no acredita volúmenes existentes. Registrar carencias y escalar sin activar opciones de pago. Seguir [respaldo y recuperación](respaldo-recuperacion.md).

Por control conservar fecha UTC, entorno, revisión Git, responsable, prueba, resultado agregado, referencia privada a evidencia y acción pendiente. No adjuntar salidas completas, identificadores personales, IP, hashes, secretos, tokens, variables, dumps ni trazas. Actualizar la [matriz](matriz-hardening.md) solo después de validar los resultados.
