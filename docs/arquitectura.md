# Arquitectura e integridad

```mermaid
flowchart LR
    B[Navegador React] -->|HTTPS| C[Caddy público]
    C --> W[Caddy frontend]
    W -->|/api/v1| A[FastAPI]
    A --> Auth[Sesiones y permisos]
    A --> POS[Reservas y abastecimiento]
    A --> M[Inventario y fiscalización]
    A --> R[Consultas y reportes]
    Auth --> DB[(Oracle FREEPDB1)]
    POS --> DB
    M --> DB
    R --> DB
    D[Demostración local] --> S[Datos sintéticos en memoria]
```

FastAPI usa un pool de python-oracledb. Las operaciones autorizadas por rol vuelven a verificar alcance mediante asignaciones con vigencia en Bolivia. El usuario de ejecución tiene permisos por objeto y columna. El usuario propietario del esquema aplica migraciones y mantiene las tablas.

| Cambio Oracle | Justificación |
| --- | --- |
| `WEB_SESION`, `WEB_INTENTO_ACCESO`, `WEB_RECUPERACION` | Revocación persistente, control de intentos entre procesos y recuperación de un solo uso sin almacenar el token original. |
| Rol único por cuenta, correo y campos de auditoría | El perfil web no acumula privilegios. El correo permite recuperación y el evento conserva rol, IP y motivo. |
| RFID normalizado y límite de habilitaciones | El RFID identifica el vehículo junto a la placa. Se permiten más vehículos que habilitaciones subvencionadas. Se preservan las habilitaciones y sus vencimientos. |
| `WEB_RESERVA_CARGA` | Una reserva puede consumir capacidad efectiva de despacho y cupo temporalmente sin crear una venta. Su código permite reintentos y referencia la carga persistida al confirmarse. |
| Respuesta de reclamo y campos de estación | La respuesta se presenta al propietario, mientras la transición queda en auditoría. Responsable, horario y contacto completan los datos administrativos. |

## Abastecimiento

La reserva Oracle dura hasta cinco minutos y termina antes del cambio de fecha en Bolivia. Dos confirmaciones de igual código y volumen devuelven la misma carga si la primera persistió. El procedimiento PL/SQL aplica la cantidad dispensada al cupo y al tanque. Se bloquean persona y tanque en el mismo orden. Las vistas previas se revierten mediante savepoint; Oracle puede avanzar secuencias en esas simulaciones. La ausencia de hardware se gestiona mediante un adaptador de demostración explícito, restringido a datos de ejemplo.

Con un máximo de vehículos reducido, la elegibilidad en el despacho prioriza las habilitaciones más antiguas. Un cupo semanal ya creado conserva su asignación. Cuando aún no existe, se toma la política vigente al lunes, con la primera política de la semana como alternativa de arranque si no existía una el lunes.

Las alertas geográficas usan Haversine y una referencia académica de 120 km/h. La evaluación de frecuencia usa un intervalo inicial de tres minutos. Las alertas de inventario comparan la diferencia con el mayor entre 50 L y 1 % del saldo esperado. Los umbrales requieren calibración antes de un uso fuera de la demostración.

El esquema histórico guarda marcas `TIMESTAMP` sin zona. Los reportes por días convierten el período boliviano a UTC y presuponen el servidor Oracle en UTC. Compruebe esa propiedad antes de interpretar series históricas o preparar una migración de zona.

## Alcance offline

El instalador PWA solo conserva recursos públicos de interrupción y marca la conectividad. Los endpoints, comprobantes y datos privados se sirven con `no-store`. Las reservas por dispositivo, la cola internacional y la conciliación offline siguen pendientes.

## V2

React consulta el resumen por período y alcance. Las listas paginadas se filtran y ordenan en Oracle. FastAPI resuelve el propietario o la asignación vigente en cada petición. El navegador conserva únicamente las páginas solicitadas. Los agregados y las tarifas se calculan en Oracle. La gráfica diaria usa HTML nativo y el mapa se carga al abrir el panel correspondiente. Las operaciones del POS siguen pasando por el procedimiento de Oracle y los bloqueos por persona y tanque.
