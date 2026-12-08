# Auditoría técnica de SIGES-BO

## Base de trabajo

Se revisó el repositorio local `control-de-carburante-en-Bolivia`, rama `feature/web-oracle-primer-flujo`, con base `c4424b0`. El ZIP contiguo es una distribución histórica. Para las migraciones se tomó como referencia la versión de los cuatro módulos SQL del repositorio. El diagrama ER y el verificador de 30 tablas tenían cambios locales previos.

| Módulo | Tablas | Objetos operativos de partida | Brecha principal |
| --- | ---: | --- | --- |
| Personas y subvenciones | 7 | Claves de persona y placa, cupo por persona y semana, habilitación, trigger de vehículos | El trigger limita vehículos activos. El límite corresponde a habilitaciones vigentes. Falta identificación documental flexible y RFID. |
| Estaciones y administración | 12 | Asignaciones, precios vigentes, equipos, lotes y procedimiento de recepción | Vigencias sin protección general contra solapamientos. Faltan proveedores, turnos y estados de estación adicionales. |
| Abastecimiento | 6 | Registro de carga, vistas de resumen y movimiento de recepción. El procedimiento bloquea persona y tanque y deja la confirmación al cliente. | Exige habilitación incluso para tarifa internacional. Faltan reservas, acreditación de identidad, dispensación parcial, reintentos y compensaciones. |
| Fiscalización | 5 | Alertas, historial, bloqueos, reclamos y auditoría | Faltan transiciones aplicativas, alertas calculadas, trazabilidad por operación y alcance territorial uniforme. |

Las migraciones preexistentes vinculan cuentas a personas, amplían la validación de bloqueos y conceden permisos de ejecución y lectura. El procedimiento histórico de recepción actualiza el saldo. Un script aparte sincroniza movimientos anteriores y el trigger del módulo 03 impide editar o eliminar movimientos. La migración 006 incorpora el movimiento de entrada a la misma transacción de recepción.

## Línea base web

| Capacidad | Estado al iniciar |
| --- | --- |
| Aplicación local independiente | Demo sintética con los seis perfiles, carga de ejemplo y consultas. Mantiene estado en memoria. |
| API Oracle | Inicio de sesión Argon2, consultas básicas por rol y simulación con reversión. La confirmación exige una versión de esquema aún inexistente. |
| Alcance | Los listados de estaciones y alertas permiten un alcance más amplio que el especificado para cuentas regionales y de estación. El rol múltiple se admite en el esquema inicial. |
| Sesiones | Cookie firmada con caducidad y contador de intentos en memoria. El cierre originalmente solo retiraba la cookie. |
| Operaciones offline, reportes, administración nacional | Sin implementación completa. |
| Pruebas ejecutadas al inicio | 7 pruebas Python aprobadas mediante datos sintéticos o dobles de Oracle. |

## Acceso a infraestructura

El puerto local del túnel Oracle configurado estaba cerrado y las contraseñas de ejecución y administración estaban vacías. El inventario de arriba describe los objetos del repositorio. La instalación efectiva, restricciones habilitadas, datos existentes y validez de objetos en FREEPDB1 requieren verificación en el servidor. Antes de aplicar cambios, ejecutar el verificador de 30 tablas, revisar `USER_OBJECTS`, `USER_ERRORS` y `USER_CONSTRAINTS` y obtener un respaldo del esquema. Oracle confirma DDL implícitamente.
