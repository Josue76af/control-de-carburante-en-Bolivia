# Evidencias del punto 3.8

Base de revisión `main` en `0ddd0450a`. Rama `feature/dashboard-9-kpi-final`. La [guía de defensa](defensa-9-indicadores.md) contiene los nueve SQL, el alcance, las unidades y las limitaciones.

## Verificado localmente

| Ejecución | Resultado y alcance |
|---|---|
| Backend · `python -m pytest -q --tb=line` | 42 aprobadas, 13 omitidas por configuración Oracle y un aviso de deprecación de Starlette. |
| Frontend · `npm run build` | TypeScript y Vite compilaron correctamente. |
| Playwright · Chrome, un trabajador, demo local y vista previa de producción | 18 aprobadas y 6 omitidas por falta de Oracle. La suite incluye PWA y anchos de 360, 390, 768, 1024, 1440 y 1920 px. |
| [Prueba móvil nueva](../frontend/tests/indicadores.spec.ts) | A 360 px, con respuestas interceptadas, se comprobaron nueve tarjetas, tres grupos, fechas históricas, cambio de estación, navegación al balance, segunda página y botones de exportación. |
| [Pruebas del proyecto](../backend/tests/test_proyecto.py) | Validación de roles, restricciones y parámetros SQL, límites de fecha, catálogo, paginación, coincidencia del SQL documentado y generación de CSV, XLSX y PDF con filas de prueba. |

El SQL del detalle se extrajo de la función que prepara las consultas. La coincidencia textual se valida automáticamente. Los resultados de pruebas anteriores de la V2 corresponden a otra revisión.

## Pendiente de ejecución con Oracle

Durante esta revisión los puertos de Oracle local 1521 y 15529 estaban sin servicio. Quedan pendientes la compilación SQL en Oracle, las nueve comparaciones numéricas, la comprobación de 50.000 cierres históricos, las asignaciones contra datos reales y las descargas con datos Oracle.

En una copia local con la semilla nacional, usar las variables privadas ORACLE_USER=CARBURANTES_API, ORACLE_PASSWORD y ORACLE_DSN con la dirección 127.0.0.1. Se necesita un supervisor activo con una estación asignada y otra ajena. Desde backend ejecutar únicamente la prueba de lectura siguiente en PowerShell.

```powershell
$env:SIGES_TEST_KPI='1'
python -m pytest -v tests/test_proyecto.py::test_direct_oracle_comparison
```

El ensayo sustituye la dependencia de autenticación por perfiles de prueba, mantiene el acceso de lectura del usuario API y compara las nueve tarjetas con los bloques SQL documentados. También compara los conteos de detalle, comprueba la estación compartida con el supervisor y verifica el rechazo de la estación ajena. El ensayo no crea cuentas. Los bloques comparten la lógica del detalle con FastAPI. Para la defensa, conservar por separado las salidas del cliente Oracle y las respuestas del endpoint `GET /api/v1/reportes/proyecto?desde=2025-01-01&hasta=2025-07-31`, sin cookies ni identificadores personales.

Con la web de ensayo, ingresar con los perfiles existentes, abrir Resumen, elegir el período de demostración y verificar cada enlace al detalle. Contrastar las descargas CSV, XLSX y PDF para una estación autorizada. Registrar fecha, versión, rol, filtro y diferencias. El KPI 6 puede quedar sin base previa y el 8 puede devolver cero si faltan alertas registradas.

## Despliegue manual

Tras la revisión del PR y la aceptación en ensayo, conservar el commit e imágenes anteriores. Usar la configuración HTTPS habitual del servidor. La entrega solo requiere publicar backend y frontend, en ese orden. Desde la raíz y con REVISION_APROBADA y DOMAIN configurados, detenerse ante cualquier error.

```bash
git rev-parse HEAD > ../siges-anterior-38.txt
git fetch origin
git switch --detach "$REVISION_APROBADA"
docker compose -f docker-compose.yml -f deploy/compose.https.yml config --quiet
docker compose -f docker-compose.yml -f deploy/compose.https.yml build backend frontend
docker compose -f docker-compose.yml -f deploy/compose.https.yml up -d --no-deps backend
curl -fsS "https://${DOMAIN}/api/v1/health"
docker compose -f docker-compose.yml -f deploy/compose.https.yml up -d --no-deps frontend
```

Comprobar panel, permisos y exportación. Para volver a la versión previa, restaurar las imágenes guardadas o ejecutar `git switch --detach "$(cat ../siges-anterior-38.txt)"` y reconstruir ambos servicios. Conservar los datos actuales. Esta entrega no requiere migraciones ni repoblación.
