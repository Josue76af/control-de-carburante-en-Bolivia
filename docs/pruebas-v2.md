# Pruebas de la V2

| Verificación local | Resultado registrado |
|---|---|
| pytest con Oracle | 33 pruebas aprobadas. Un aviso de deprecación de Starlette. |
| Playwright | 21 pruebas aprobadas en la ejecución anterior a los últimos ajustes de presentación. Incluye los seis perfiles y seis anchos de pantalla entre 360 y 1920 px. |
| Compilación final | TypeScript y Vite completaron el build. |
| Migración de la semilla | 1.000 propietarios, 1.500 vínculos de vehículos y 50.000 cargas con sus salidas de inventario. Cero objetos inválidos. |

El archivo JavaScript del dashboard pasó de 434.328 a 8.945 bytes antes de compresión. En una medición local de siete lecturas por versión sobre el mismo período, la mediana del reporte de estaciones pasó de 59,98 a 56,21 ms y la del historial vehicular de 72,40 a 120,17 ms. Los resultados dependen de la carga local.

[Panel anterior](evidencias/panel-antes.png) · [Panel actualizado](evidencias/panel-despues.png) · [Verificación SQL](../database/semillas/05_verificar_v2.sql)

La validación en AWS y el ensayo de recuperación quedan pendientes. El cálculo de consumo esperado requiere kilometraje y consumo de referencia. La fiscalización utiliza la auditoría funcional de la aplicación.
