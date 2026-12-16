# Data Pump y recuperación aislada

Procedimiento propuesto, todavía sin ensayo. El responsable DBA coordina con infraestructura. La exportación lógica de un esquema no cubre por sí sola archivos físicos, redo, configuración de red, cuentas externas ni toda la PDB.

## Política propuesta

Exportación diaria en ventana de baja actividad y antes de cambios relevantes. Conservar siete diarias, cuatro semanales y tres mensuales en almacenamiento cifrado, con copia fuera de la instancia, control de acceso independiente, protección frente a borrado y ensayo mensual. RPO objetivo de 24 horas y RTO objetivo de 4 horas. Medir la antigüedad del último punto recuperable y el tiempo desde la declaración de incidente hasta la validación funcional. No hay valores medidos.

## Exportación

1. Confirmar en SQL*Plus el servicio FREEPDB1 y la instancia de origen. Verificar versión, espacio, cuota para la tabla de trabajo de Data Pump y disponibilidad de undo. El DBA debe haber autorizado un objeto DIRECTORY llamado SIGES_DP en la PDB que apunte a una ruta privada del **servidor Oracle**, accesible al proceso Oracle. Confirmar permisos READ y WRITE del responsable, sin permisos para la API. No usar una carpeta servida por Caddy. Verificar volumen cifrado y acceso exclusivo al directorio, modo 700 en Linux. Sin estos requisitos, detenerse.
2. Durante una pausa coordinada de escrituras, obtener el SCN con `SELECT current_scn FROM v$database` bajo una cuenta ya autorizada y guardar los resultados de 01 y 03. Confirmar que no hubo escrituras ni DDL entre la toma del SCN y los conteos. Registrar fecha UTC, versión Oracle y Data Pump, migraciones, SCN, responsable y tamaño en un manifiesto privado. Si la pausa es inviable, comparar contra conteos de la misma instantánea obtenidos por el DBA.
3. Usar el cliente compatible, introducir la clave solo cuando la solicite y proporcionar únicamente el SCN numérico verificado. Ejecutar en Bash. Evitar trazas y proteger los logs del servidor.

```bash
set -eu
umask 077
lote=$(date -u +%Y%m%dT%H%M%SZ)
read -r -p 'SCN de origen verificado: ' scn
[[ $scn =~ ^[0-9]+$ ]] || exit 2
expdp CARBURANTES@FREEPDB1 schemas=CARBURANTES directory=SIGES_DP \
  dumpfile="siges_${lote}.dmp" logfile="export_${lote}.log" flashback_scn="$scn"
```

4. Registrar el lote. Revisar el resultado y las advertencias en privado. No aceptar una exportación parcial. En la ruta del DIRECTORY, con el mismo lote y acceso autorizado, comprobar integridad sin mostrar la suma. El umask del cliente no controla los archivos del servidor.

```bash
umask 077
archivo="siges_${lote:?Indique el lote}.dmp"
test -s "$archivo" || exit 1
sha256sum "$archivo" > "$archivo.sha256"
sha256sum --check --status "$archivo.sha256" || exit 1
```

5. Limitar dump, comprobante y logs a su custodio, modo 600. Guardar el comprobante autenticado por separado y transferir por canal cifrado a destino restringido con cifrado verificado. Verificar después de cada traslado. No subirlos al repositorio ni adjuntar capturas. No se presupone disponibilidad de opciones comerciales de cifrado Oracle.

## Restauración y recuperación

1. En **otra instancia aislada**, sin ruta a producción, correo ni procesos externos, preparar una PDB vacía SIGES_ENSAYO de versión compatible, con esquema CARBURANTES vacío, cuota, tablespaces y destinatarios de grants necesarios preaprovisionados por el DBA. No reutilizar secretos operativos. Desactivar trabajos automáticos en el entorno de ensayo antes de importar. Su SIGES_DP debe ser independiente. Usar configuración de nombres exclusiva del laboratorio, sin alias productivos.
2. Verificar en SQL*Plus con la misma cuenta y alias de importación `SELECT SYS_CONTEXT('USERENV','DB_UNIQUE_NAME'), SYS_CONTEXT('USERENV','CON_NAME'), USER FROM dual` y `SELECT COUNT(*) FROM user_objects`. Si la instancia no es la independiente, la PDB no es SIGES_ENSAYO o hay objetos, detenerse. Verificar la copia con el comprobante de confianza y el mismo lote. Solo entonces ejecutar en el laboratorio.

```bash
sha256sum --check --status "siges_${lote:?Indique el lote}.dmp.sha256" || exit 1
impdp CARBURANTES@SIGES_ENSAYO schemas=CARBURANTES directory=SIGES_DP \
  dumpfile="siges_${lote}.dmp" logfile="import_${lote}.log"
```

3. Rechazar errores de importación y objetos omitidos. Comparar 01 y 03 con el manifiesto, incluyendo personas, vehículos, estaciones, cupos, solicitudes, cargas, auditoría, roles, restricciones habilitadas y validadas, objetos válidos, triggers y cero huérfanos. Las 50.000 cargas históricas son la referencia inicial, el total puede crecer. Revisar 02 y 04. Ejecutar 05 solo en copia desechable. Mantener sesiones y datos recuperados inaccesibles a usuarios externos.
4. En incidente, preservar el origen, seleccionar la última copia íntegra, repetir el proceso en infraestructura independiente y documentar diferencias, pérdida potencial y tiempos. Antes de habilitar tráfico, requerir autorización de responsables, invalidación controlada de sesiones y enlaces anteriores, verificación de secretos, pruebas de los seis perfiles, POS y nueve indicadores. Cambiar el destino solo bajo un plan de recuperación aprobado con retorno al entorno anterior si es seguro. Nunca importar sobre la base operativa ni eliminar volúmenes.
