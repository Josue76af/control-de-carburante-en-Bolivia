# Diccionario de la V2

El [modelo de entidades](ER_siges_bo.mmd) documenta las relaciones existentes. Estas columnas amplían el modelo de la demostración académica.

| Tabla y columna | Tipo y significado |
|---|---|
| PERSONA.CI | Texto único. Los propietarios de la semilla nacional utilizan ocho dígitos, incluidos ceros iniciales. La regla describe el escenario académico. |
| PERSONA.SEMILLA_NUM | Ordinal único dentro de la semilla. NULL identifica una persona sin procedencia de demostración certificada. |
| VEHICULO.PLACA | Texto único. Cuatro dígitos y tres letras ASCII mayúsculas en la semilla nacional. |
| VEHICULO.RFID | Texto con índice único normalizado. Ocho dígitos hexadecimales para el adaptador sintético. |
| VEHICULO.SEMILLA_NUM | Ordinal único de la unidad sintética. El POS comprueba también la procedencia del propietario y de la estación. |
| VEHICULO.CILINDRADA_CC | Entero positivo en cc o NULL cuando se desconoce. Los modelos de demostración tienen valores de referencia académicos. |
| ESTACION_SERVICIO.SEMILLA_NUM | Ordinal de 1 a 20. La API de administración de estaciones carece de permiso de escritura en esta columna. |
| WEB_USUARIO_PERSONA | Enlace entre el usuario de la aplicación y la PK de PERSONA. Permite cambiar el CI sin perder la cuenta vinculada. |
| CUPO_SEMANAL | Litros asignados y consumidos por persona y semana. Los vehículos comparten el saldo del titular. |
| DETALLE_CARGA | Litros, precio unitario y subtotal en Bs por tarifa aplicada. Los comprobantes preservan los importes de la operación. |
| MOVIMIENTO_INVENTARIO | Entradas y salidas en litros, vinculadas a recepción o carga. |
| MEDICION_INVENTARIO | Lectura física de un tanque en un instante. Se distingue de una entrada o salida. |

La placa, el CI y el RFID son claves de consulta. Las relaciones, el historial y las reservas utilizan IDs técnicos. Para introducir otro tipo de lector, incorpore su formato al adaptador correspondiente y conserve las verificaciones de titular, estación y evidencia de identidad.
