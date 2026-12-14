# Matriz de permisos aplicados

Los seis perfiles son excluyentes por cuenta. Se comprueban desde FastAPI y, en operaciones críticas, mediante las asignaciones y objetos Oracle. Una asignación es efectiva desde su fecha de inicio e incluye las fechas anteriores al fin. El auditor sin estaciones asignadas recibe un conjunto vacío de operaciones territoriales.

| Función | Propietario | Operador | Admin. estación | Supervisor | Admin. central | Auditor |
| --- | --- | --- | --- | --- | --- | --- |
| Resumen | Datos propios | Cargas propias asignadas | Asignadas | Asignadas | Nacional | Asignadas |
| Estaciones | Activas, ubicación | Asignadas | Asignadas | Asignadas | Nacional, alta y edición | Asignadas |
| Vehículos y cupos | Propios | Consulta para atención con estación vigente | Consulta vinculada a su estación | Consulta vinculada a zona asignada | Consulta nacional | Consulta vinculada a su estación |
| POS Oracle académico | — | Estación vigente, con adaptador habilitado | — | — | — | — |
| Inventario | — | Mangueras de estaciones asignadas | Consulta, recepción y medición | Consulta asignada | Consulta nacional | Consulta asignada |
| Alertas | Propias | — | Consulta y revisión asignada | Consulta y revisión asignada | Consulta y revisión nacional | Consulta asignada |
| Reclamos | Crear y consultar propios | — | Consultar y responder asignados | — | Consultar nacional | — |
| Auditoría | — | — | — | — | Nacional | Cargas en estaciones asignadas |
| Políticas y precios | — | — | — | — | Crear nuevas vigencias | — |
| Reportes y comprobantes | Propios | Propios dentro de su asignación | Asignados | Asignados | Nacional | Asignados |

El catálogo de reportes muestra los conjuntos disponibles para el perfil. Las alertas del propietario se filtran por la persona registrada en el evento, preservando la separación frente a transferencias de vehículos.
