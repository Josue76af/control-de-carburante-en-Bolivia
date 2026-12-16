# Alta por lotes de propietarios en SIGES-BO

La meta son 1.000 filas en `USUARIO_SISTEMA`, incluidos los usuarios históricos inactivos. No implica 1.000 accesos activos. En la medición de AWS se informaron 26 cuentas y 999 personas elegibles. Si esos números se mantienen, se crean 974 cuentas en 19 lotes de 50 y uno de 24. Quedan 25 personas elegibles sin cuenta.

El CSV antiguo con 230 filas se conserva separado, privado y sin distribuir. No se confirmaron altas de ese intento en Oracle. El generador anterior escribía el archivo antes de un único commit. Ese orden permite un archivo incompleto aunque la transacción no llegue a confirmarse. No hay evidencia que atribuya la interrupción a falta de memoria. La referencia de EC2 es 3,7 GB de RAM y 4 GB de swap.

## Antes de operar

1. Validar primero en una [copia Oracle independiente](seguridad/respaldo-recuperacion.md) con datos sintéticos, servicio `SIGES_ENSAYO`, sin rutas a producción y sin correo. No usar el mismo directorio de credenciales para dos bases. Confirmar identidad de la instancia además del nombre de la PDB. No desplegar hasta aprobar el ensayo.
2. Contar con respaldo recuperable. Comparar los conteos de `database/seguridad/01_diagnostico.sql` antes y después. Programar una ventana sin altas paralelas ni edición de usuarios o personas. La fila de versión 012 coordina el generador con la gestión 013. Otros clientes que no usen ese bloqueo podrían cambiar el total. La verificación final también mantiene el bloqueo mientras comprueba Argon2id.
3. Desde la raíz de la revisión aprobada, construir la imagen del backend con una etiqueta separada. No es necesario reiniciar servicios ni montar el volumen Oracle. Usar Bash con Docker autorizado desde el mismo usuario Linux durante toda la serie. Desactivar trazas y usar almacenamiento persistente privado en un volumen cifrado que admita enlaces físicos y fsync.

```bash
set +x
umask 077
docker build --tag siges-backend:semilla-lotes ./backend
```

La imagen incluye el generador y conserva el comando normal de la API. Estos comandos lo sustituyen solo para el contenedor temporal. No se necesitan puertos publicados. La imagen anterior al cambio no incluye el archivo.

El argumento `--expect-pdb` contrasta el destino con `CON_NAME`. El diario conserva también `DB_UNIQUE_NAME` y el usuario de sesión, obtenidos de Oracle mediante [SYS_CONTEXT](https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/SYS_CONTEXT.html) y USER. Dos instalaciones clonadas pueden compartir nombres. Verificar el DSN y separar los archivos de cada instalación.

## Ensayo obligatorio

Configurar en el host de ensayo el nombre de la red Docker existente que comparte Oracle. En el directorio privado preparar `owner.env` mediante el gestor de secretos o editor seguro con modo 600 y propietario igual al usuario que lanza el comando. Incluir únicamente `ORACLE_ADMIN_USER` con valor CARBURANTES, `ORACLE_ADMIN_PASSWORD` y `ORACLE_DSN` del ensayo, por ejemplo `oracle-free:1521/SIGES_ENSAYO`. No reutilizar el archivo de la API ni pasar claves como argumentos. No guardar el archivo en el repositorio. Usar la sintaxis de dotenv con las comillas apropiadas para la clave.

```bash
PDB=SIGES_ENSAYO
PRIVADO="$HOME/siges-privado/semilla-ensayo-v2"
install -d -m 700 "$PRIVADO" "$PRIVADO/salida"
read -r -p 'Red Docker privada de Oracle de ensayo: ' RED_ORACLE
```

Después de preparar `owner.env`, definir esta función en la misma consola. El directorio `salida` del host persiste cuando se elimina el contenedor. La función solo monta el archivo de conexión de lectura y esa carpeta.

```bash
siges_generar_propietarios() {
  test -f "$PRIVADO/owner.env" && test ! -L "$PRIVADO/owner.env" || return 2
  test "$(stat -c '%u:%a' "$PRIVADO/owner.env")" = "$(id -u):600" || return 2
  docker run --rm --network "${RED_ORACLE:?Falta la red privada}" \
    --user "$(id -u):$(id -g)" --read-only --cap-drop ALL \
    --security-opt no-new-privileges \
    --mount "type=bind,src=$PRIVADO/owner.env,dst=/app/.env,readonly" \
    --mount "type=bind,src=$PRIVADO/salida,dst=/privado" \
    siges-backend:semilla-lotes python -B -u /app/seed_owner_accounts.py \
    --expect-pdb "${PDB:?Falta la PDB}" --batch-size 50 "$@"
}
siges_generar_propietarios --dry-run
```

Sin `--apply` solo se realizan lecturas, sin FOR UPDATE, archivos ni generación de claves. Verificar los conteos antes de aplicar. El tamaño se puede cambiar entre 1 y 1.000. El valor predeterminado es 50. Ejecutar únicamente sobre la copia durante el ensayo.

```bash
siges_generar_propietarios --apply --credentials-out /privado/propietarios-lotes-v2.csv
```

En el ensayo interrumpir después de un lote confirmado y repetir el mismo comando. Verificar que el siguiente lote conserve las altas anteriores. Comparar el resultado final con las consultas de control. Los casos de pérdida de respuesta al commit se simulan en la suite sin provocar fallos en Oracle.

## AWS después de aprobar el ensayo

En EC2, construir la misma revisión con la etiqueta anterior y volver a definir la función anterior si cambió la consola. Preparar un `owner.env` diferente en el directorio de AWS con el DSN privado de FREEPDB1. No imprimir variables, el archivo de configuración completo ni el contenido del CSV. Confirmar que la red elegida corresponde a `ORACLE_DOCKER_NETWORK` del despliegue.

```bash
set +x
umask 077
PDB=FREEPDB1
PRIVADO="$HOME/siges-privado/semilla-aws-v2"
install -d -m 700 "$PRIVADO" "$PRIVADO/salida"
read -r -p 'Red Docker privada de Oracle en EC2: ' RED_ORACLE
# Una vez preparado el archivo privado owner.env de AWS
siges_generar_propietarios --dry-run
```

Si el plan aún muestra 26 existentes, 999 elegibles y 974 altas, con la ventana aprobada ejecutar lo siguiente. Si cambió, revisar el nuevo plan. No descontar las 230 líneas antiguas.

```bash
siges_generar_propietarios --apply --credentials-out /privado/propietarios-lotes-v2.csv
```

## Interrupciones y conciliación

- Cada lote vuelve a consultar el total, propietarios activos con CI de semilla, vínculos y nombres ocupados. Inserta cuenta con clave aleatoria individual y Argon2id, rol PROPIETARIO, vínculo y auditoría en la misma transacción. Un fallo revierte el lote abierto. Los anteriores conservan su commit.
- Antes de cada commit, el programa escribe y sincroniza un diario privado junto a la salida, `.propietarios-lotes-v2.csv.seed-journal`. Contiene claves en claro igual que el CSV. El directorio es 700 y los archivos son 600. Proteger también los temporales `*.seed-tmp` que podrían quedar si muere el proceso. No copiar, editar, publicar ni usar el diario como CSV.
- Si falla el proceso o se pierde la respuesta de Oracle, verificar primero que el proceso anterior terminó. Revisar la etapa, lote y código ORA si existe. Repetir **el mismo comando de aplicación, base, usuario Linux, montaje y nombre de salida**. No renombrar ni eliminar el diario. Una simulación muestra el saldo, pero no termina la exportación. Incluso con cero altas pendientes hay que reanudar si falta el CSV.
- Al recuperar el bloqueo se verifica el diario contra identificadores, CI, vínculo, rol, estados y contraseña Argon2id. Un lote pendiente íntegro se conserva. Si ninguna de sus cuentas existe y todos siguen elegibles, se descartan esas claves pendientes y se genera otro lote. Si solo se encuentra una parte, hay una identidad distinta, falta un confirmado o cambia una clave, se detiene la publicación. Preservar la evidencia privada y escalar al DBA. No regenerar por otra ruta para evadir el conflicto.
- Solo tras alcanzar la meta y verificar todas las cuentas de la serie se publica el CSV nuevo mediante enlace exclusivo. El identificador de ingreso es el CI con ceros iniciales. El archivo incluye solo las altas de esta serie. Si el CSV ya existe, no se reemplaza. Si se interrumpió justo después de publicarlo y queda también el diario, no repetir con otro nombre. Validar recuentos y custodiar ambos hasta que el responsable confirme el cierre. Perder el directorio privado impide recuperar las claves desde los hashes.

## Comprobaciones sin divulgar datos

```bash
siges_generar_propietarios --dry-run
wc -l < "$PRIVADO/salida/propietarios-lotes-v2.csv"
```

Para el escenario inicial se esperan 1.000 usuarios, cero altas previstas y 975 líneas con cabecera. Contrastar las diferencias respecto de la línea base con estas consultas de lectura bajo CARBURANTES. Esperar 974 vínculos nuevos de propietario y 974 eventos adicionales. Los totales de personas, vehículos, cupos y abastecimientos deben mantenerse sin otras operaciones concurrentes.

```sql
SELECT COUNT(*) FROM usuario_sistema;
SELECT COUNT(*) FROM web_usuario_persona w
JOIN usuario_rol ur ON ur.id_usuario=w.id_usuario
JOIN rol r ON r.id_rol=ur.id_rol WHERE r.nombre='PROPIETARIO';
SELECT COUNT(*) FROM auditoria_funcional
WHERE objeto='USUARIO_SISTEMA' AND accion='INSERT' AND motivo_evento='SEMILLA_PROPIETARIO';
```

En la copia, probar el acceso con una cuenta nueva y una previa mediante un canal privado. Guardar únicamente totales, fecha, revisión y resultado. No incluir el CSV, el diario ni capturas de claves en GitHub.

## Pruebas locales

En `backend`, ejecutar `python -m pytest -q tests/test_seed_batches.py` con las dependencias de prueba instaladas. Se usa una copia sintética SQLite en memoria con adaptación del dialecto, sin conexión a Oracle. Para probar la carga completa con el coste Argon2id real, ejecutar `SIGES_TEST_FULL_ARGON2=1 python -m pytest -q tests/test_seed_batches.py::test_full_copy`. Los resultados locales no acreditan la compatibilidad del driver, bloqueo ni persistencia del volumen en EC2.
