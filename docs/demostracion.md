# Demostración para evaluación

## Recorrido inmediato

1. En la portada, abra el mapa de estaciones ficticias y seleccione un departamento. Use el recorrido de identificación, validación y registro.
2. Elija **Ver demostración** y abra **Propietario**. Revise vehículos, cupo e historial.
3. Cierre sesión desde el menú de perfil y abra **Operador de estación**. Seleccione **Punto de abastecimiento**. Busque `SIM-0001`, elija estación 01 y manguera M1, ingrese 2,50 L y active la verificación biométrica simulada. Simule la operación y confirme. La carga actualiza únicamente el estado sintético del servidor local.
4. Para comparar resultados, use `SIM-0007` en estación 01 para el escenario de viaje imposible, `SIM-0008` para bloqueo y `SIM-0009` para vehículo inactivo. En estación 03 la manguera M1 tiene 2 L. `SIM-0010` tiene cupo agotado y usa M2.
5. Cierre sesión y recorra administrador de estación, supervisor regional, administrador central y auditor. Use el buscador de módulos y el tema oscuro.

## Recorrido previsto en Oracle sintético

Después de instalar migraciones y semillas en el ambiente de prueba, use las cuentas del CSV privado. Para la carga, ingrese CI `DEMO-SIG-0001`, placa `DS-0001`, RFID `DEMO-RFID-0001` y manguera M1 de la estación 01. Compare la huella simulada con la identificación alternativa, que aplica únicamente tarifa internacional. Autorice 4,50 L, registre 2,25 L y abra el comprobante. En el reporte de vehículo busque el código de operación.

El administrador de estación puede registrar una medición, una recepción o responder el reclamo de ejemplo según su asignación. El administrador central puede abrir políticas, precios y reportes. El auditor recibe datos de las estaciones que le asignaron. Los pagos, verificaciones y tarifas sintéticas forman parte del entorno académico.
