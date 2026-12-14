# Plan y evidencia de pruebas

## Ejecución

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
cd ..\frontend
pnpm run build
$env:SIGES_E2E_BROWSER='msedge'
pnpm exec playwright test --workers=1
```

Playwright usa la demo en `http://127.0.0.1:5173`. Se puede cambiar con `SIGES_E2E_URL`. En Oracle real, use el ambiente sintético separado y configure `SIGES_ORACLE_TEST_DSN`, `SIGES_ORACLE_TEST_OWNER_PASSWORD`, `SIGES_ORACLE_TEST_API_PASSWORD`, `SIGES_ORACLE_TEST_OPERATOR` y `SIGES_ORACLE_TEST_OPERATOR_PASSWORD`. La prueba de escritura requiere además `SIGES_ORACLE_TEST_WRITES=1`.

Para incluir la prueba PWA, sirva la compilación con `pnpm exec vite preview --host 127.0.0.1 --port 4173` y configure `SIGES_PWA_URL=http://127.0.0.1:4173` al ejecutar Playwright.

## Resultados ejecutados

| Comprobación | Resultado |
| --- | --- |
| pytest | 13 aprobadas y 2 omitidas por falta de configuración del Oracle sintético. |
| Compilación TypeScript y Vite | Correcta. Vite informó avisos de empaquetado de dependencias. |
| Playwright en Edge | 9 aprobadas. Incluye los seis perfiles, el flujo de operador, el mapa móvil, el acceso a un enlace interno y la pantalla PWA sin conexión. |
| API en proceso Oracle | `GET /api/v1/config` y `GET /api/openapi.json` devolvieron 200. `GET /api/v1/health` devolvió 503 con el túnel inactivo. |
| Compose y Caddy | `compose config --quiet` aprobó ambos archivos combinados. Caddy adaptó las dos configuraciones. Se usaron ejecutables oficiales temporales y un dominio de ejemplo. |
| Oracle y AWS | Sin ejecución de migraciones ni pruebas persistentes. Sin construcción de imágenes ni despliegue en EC2. |

## Escenarios de aceptación

| ID | Caso y datos | Resultado esperado | Evidencia actual |
|---|---|---|---|
| Q01 | Persona con saldo y vehículo habilitado | Tarifa subvencionada hasta el saldo | Confirmación en demo local |
| Q02 | Cupo agotado | Internacional para todo el volumen | Escenario local disponible |
| Q03 | 25 L solicitados con 8 L disponibles | 8 L subvencionados, 17 L internacionales | Oracle pendiente |
| Q04 | Dos vehículos habilitados de la misma persona | Comparten un cupo | Oracle pendiente |
| Q05 | Tercer vehículo de la persona, sin habilitación | Precio internacional | Semilla `DS-1500`; Oracle pendiente |
| Q06 | Nuevo máximo de vehículos | Aplica con la vigencia nueva | Oracle pendiente |
| Q07 | Cruce de domingo a lunes en La Paz | Cupo nuevo a las 00:00, sin remanente | Oracle pendiente |
| Q08 | Política cambia después de una venta | Históricos conservan cupo, tarifa e importes | Oracle pendiente |
| Q09 | Huella simulada correcta | Elegible para subvención con las demás condiciones | Confirmación en demo local |
| Q10 | Huella fallida, identificación alternativa | Internacional; no reduce cupo | Prueba Oracle definida |
| Q11 | Identidad no establecida | Rechazo sin despacho | Oracle pendiente |
| Q12 | Combustible de manguera distinto al vehículo | Rechazo sin afectar inventario | pytest en demo local |
| Q13 | Solicitud excede capacidad nominal | Rechazo | Oracle pendiente |
| Q14 | Reserva más alta que el saldo del tanque | Rechazo | Escenario local disponible |
| Q15 | Estación suspendida | No permite nuevas operaciones | Oracle pendiente |
| Q16 | Operador sin asignación | Rechazo de acceso | Restricción por rol ejecutada; asignación Oracle pendiente |
| Q17 | Reserva 4,50 L, despacho 2,25 L | Descontar y cobrar únicamente 2,25 L | Regla de cálculo parcial ejecutada; Oracle pendiente |
| Q18 | Confirmación repetida, mismo código y volumen | Una sola venta y un solo movimiento | pytest en demo local; prueba Oracle definida |
| Q19 | Anulación autorizada de venta | Compensación, datos originales conservados | Pendiente |
| Q20 | Trayecto geográfico incompatible | Aviso para revisión humana | Aviso demo y cálculo Haversine ejecutados |
| Q21 | Acumulado 24 h supera doble de capacidad | Alerta sin bloqueo | Oracle pendiente |
| Q22 | Alerta pendiente pasa a resuelta | Cambio registrado en historial y auditoría | Oracle pendiente |
| Q23 | Bloqueo y desbloqueo | Autoridad requerida, historial y efecto en carga | Bloqueo en demo; gestión Oracle pendiente |
| Q24 | Recepción compatible | Entrada, saldo y auditoría en una transacción | Oracle pendiente |
| Q25 | Recepción por encima de capacidad | Rechazo, sin movimientos parciales | Oracle pendiente |
| Q26 | Diferencia superior a 50 L o 1 % según saldo | Alerta según umbral | Oracle pendiente |
| Q27 | Reclamo y respuesta de estación | Propietario ve únicamente su propio caso | Oracle pendiente |
| Q28 | Acceso a otra estación | Aislamiento por permisos y asignación | Predicados de alcance ejecutados; Oracle pendiente |
| Q29 | Cambio administrativo de política o estación | Auditoría con identidad y valores de cambio | Oracle pendiente |
| Q30 | Intentos concurrentes de reservar cupo de la misma persona | Solo una reserva activa | Prueba Oracle definida |
| Q31 | Reservas concurrentes contra el mismo tanque | Saldo disponible nunca negativo | Oracle pendiente |
| Q32 | Pérdida de red en un navegador | Pantalla sin conexión, sin cachear datos privados | Verificación PWA separada |
| Q33 | Reconexión y entrega de operación offline | Registro autorizado y conciliación | Pendiente |
| Q34 | Sincronización offline repetida | Una única venta | Pendiente |
| Q35 | Pérdida de conexión al confirmar | Reintento recupera el resultado persistido o deja la transacción revertida | Reintento demo ejecutado; Oracle pendiente |

Ninguna prueba de demostración en memoria aprueba una regla de persistencia, concurrencia o integridad de Oracle.

Los resultados y límites de la revisión de la V2 se registran en [Pruebas V2](pruebas-v2.md).
