# Defensa del punto 3.8 · Indicadores del proyecto

En Resumen, seleccionar **Enero a julio de 2025**. El intervalo del 01/01/2025 al 31/07/2025 incluye las 50.000 cargas previstas por la semilla nacional. Otras operaciones existentes dentro de las fechas también cuentan. Los datos son sintéticos académicos.

## Cómo reproducir la consulta

Cada bloque muestra el SQL nacional para ADMIN_CENTRAL. La subconsulta es el detalle sin orden ni paginación. La consulta exterior equivale al valor de la tarjeta. En cilindradas la API usa SUM(litros) OVER () antes de limitar las barras. Para el ensayo directo enlazar :desde y :hasta como fechas Oracle. El límite superior es exclusivo. Para el cupo usar 01/01/2025 y 01/08/2025 a las 00:00. Para los demás usar los mismos días a las 04:00 UTC, equivalentes a medianoche en America/La_Paz. Las semanas de la semilla se conservan según su fecha registrada.

El administrador central consulta las nueve tarjetas. ADMIN_ESTACION, SUPERVISOR y AUDITOR ven las ocho territoriales. PROPIETARIO conserva su reporte personal de cupos y OPERADOR sus reportes operativos. El alcance nacional solo corresponde al administrador central. En los indicadores 2, 3, 6 y 7 la columna territorial es s.id_estacion, en 4 y 5 es t.id_estacion y en 8 y 9 es a.id_estacion. Al elegir estación se añade la igualdad parametrizada con :estacion antes de agrupar. Para perfiles territoriales se exige además la asignación vigente al momento de consultar. La condición aplicada a cada columna X es

```text
EXISTS (SELECT 1 FROM asignacion_estacion aa
         WHERE aa.id_usuario=:alcance_usuario AND aa.id_estacion=X
           AND aa.fecha_inicio<=TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))
           AND (aa.fecha_fin IS NULL OR aa.fecha_fin>TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))))
```

Una estación fuera del alcance devuelve 403. Los cupos no se imputan a una estación. Para propietarios el informe personal agrega c.id_persona=:persona. Las exportaciones comparten los filtros y tienen un máximo de 5.000 filas.

## Integrante 1 · Propietarios y subvención

### 1. Utilización del cupo semanal

CUPO_SEMANAL. Se incluyen las semanas cuyo lunes cae en el intervalo civil seleccionado. El porcentaje pondera por litros asignados. Permite estudiar qué proporción del cupo se utiliza. Una asignación total de cero deja el resultado vacío y las semanas sin registro quedan fuera. El cupo se comparte entre vehículos y carece de estación.

```sql
SELECT ROUND(100*SUM(litros_consumidos)/NULLIF(SUM(litros_asignados),0),2) AS valor FROM (
  SELECT TO_CHAR(c.fecha_inicio_semana,'DD/MM/YYYY') AS semana,
          COUNT(*) AS cupos,SUM(c.litros_asignados) AS litros_asignados,SUM(c.litros_consumidos) AS litros_consumidos,
          ROUND(100*SUM(c.litros_consumidos)/NULLIF(SUM(c.litros_asignados),0),2) AS porcentaje FROM cupo_semanal c WHERE 1=1 AND c.fecha_inicio_semana>=:desde AND c.fecha_inicio_semana<:hasta AND 1=1 GROUP BY c.fecha_inicio_semana
);
```

### 2. Concentración de compras por propietario

SOLICITUD_CARGA, CARGA_COMBUSTIBLE y VEHICULO. Se agrupan cargas completadas por persona y fecha de cierre. La tarjeta muestra el mayor porcentaje de litros de un titular sobre el total visible. Permite priorizar revisiones de concentración. El porcentaje depende de la cobertura territorial y por sí solo no acredita una irregularidad.

```sql
SELECT MAX(porcentaje) AS valor FROM (
  SELECT s.id_persona AS propietario, COUNT(*) AS compras, SUM(c.litros_reales) litros,
              ROUND(100*RATIO_TO_REPORT(SUM(c.litros_reales)) OVER (),2) porcentaje

          FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
          JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
          WHERE 1=1 AND s.estado='COMPLETADA'
       AND c.fecha_fin>=:desde AND c.fecha_fin<:hasta GROUP BY s.id_persona
);
```

### 3. Litros adquiridos por cilindrada

SOLICITUD_CARGA, CARGA_COMBUSTIBLE, ESTACION_SERVICIO y VEHICULO. Se suman litros de cargas completadas por fecha de cierre y cilindrada en cc. El total cubre todas las categorías y el gráfico muestra hasta cinco, ordenadas por volumen. Sirve para planificar la demanda. El detalle conserva el grupo sin dato. Las compras no permiten deducir el rendimiento del motor.

```sql
SELECT SUM(litros) AS valor FROM (
  SELECT NVL(TO_CHAR(v.cilindrada_cc),'Sin dato') AS categoria, COUNT(*) AS cargas,
                   SUM(c.litros_reales) AS litros,SUM(c.monto_total_bs) AS monto_bs FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
              JOIN estacion_servicio e ON e.id_estacion=s.id_estacion JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo WHERE 1=1 AND c.fecha_fin>=:desde AND c.fecha_fin<:hasta AND s.estado='COMPLETADA' GROUP BY NVL(TO_CHAR(v.cilindrada_cc),'Sin dato')
);
```

## Integrante 2 · Estaciones e inventario

### 4. Balance de inventario por tanque

TANQUE_ESTACION y MOVIMIENTO_INVENTARIO. Fecha del movimiento y tanque. La tarjeta mide la variación neta debida a entradas y salidas. El detalle permite localizar tanques que requieren conciliación. El saldo actual proviene de la ficha del tanque. Para reconstruir el cierre histórico hacen falta un saldo inicial y todos los ajustes. Se incluyen tanques sin movimientos con flujo cero.

```sql
SELECT SUM(recibido_l-vendido_l) AS valor FROM (
  SELECT t.id_estacion, t.id_tanque, t.codigo tanque, t.saldo_estimado_l saldo_actual_l,
              NVL(SUM(CASE WHEN m.tipo='ENTRADA' THEN m.litros END),0) recibido_l,
              NVL(SUM(CASE WHEN m.tipo='SALIDA' THEN m.litros END),0) vendido_l
              FROM tanque_estacion t LEFT JOIN movimiento_inventario m ON m.id_tanque=t.id_tanque
                AND m.fecha_hora>=:desde AND m.fecha_hora<:hasta WHERE 1=1
              GROUP BY t.id_estacion,t.id_tanque,t.codigo,t.saldo_estimado_l
);
```

### 5. Autonomía estimada por estación

TANQUE_ESTACION y MOVIMIENTO_INVENTARIO. Por estación se divide el saldo actual entre la salida media diaria del período, incluidos los días sin ventas. El mínimo identifica la estación que podría requerir reposición antes. Las estaciones sin salidas quedan sin estimación. El agregado mezcla combustibles y presupone demanda estable.

```sql
SELECT MIN(dias_estimados) AS valor FROM (
  SELECT id_estacion, SUM(saldo_actual_l) saldo_actual_l,
              ROUND(SUM(saldo_actual_l)*(CAST(:hasta AS DATE)-CAST(:desde AS DATE))
              /NULLIF(SUM(vendido_l),0),2) dias_estimados FROM (SELECT t.id_estacion, t.id_tanque, t.codigo tanque, t.saldo_estimado_l saldo_actual_l,
              NVL(SUM(CASE WHEN m.tipo='ENTRADA' THEN m.litros END),0) recibido_l,
              NVL(SUM(CASE WHEN m.tipo='SALIDA' THEN m.litros END),0) vendido_l
              FROM tanque_estacion t LEFT JOIN movimiento_inventario m ON m.id_tanque=t.id_tanque
                AND m.fecha_hora>=:desde AND m.fecha_hora<:hasta WHERE 1=1
              GROUP BY t.id_estacion,t.id_tanque,t.codigo,t.saldo_estimado_l) GROUP BY id_estacion
);
```

### 6. Incrementos inusuales del volumen de ventas

SOLICITUD_CARGA, CARGA_COMBUSTIBLE y VEHICULO. Compara cargas completadas por estación con el período inmediatamente anterior de igual duración. La tarjeta cuenta estaciones cuyo volumen aumentó al menos 50 %. Revisar entregas extraordinarias o cambios de demanda. Es un umbral académico. Sin ventas previas no se calcula la variación. El histórico completo puede carecer de período anterior.

```sql
SELECT SUM(CASE WHEN evaluacion='REVISAR' THEN 1 WHEN anterior_l>0 THEN 0 END) AS valor FROM (
  SELECT estacion, anterior_l, actual_l,
              ROUND(100*(actual_l-anterior_l)/NULLIF(anterior_l,0),2) variacion_pct,
              CASE WHEN anterior_l=0 THEN 'SIN BASE' WHEN actual_l>=1.5*anterior_l THEN 'REVISAR'
                   ELSE 'DENTRO DEL UMBRAL' END evaluacion FROM (
              SELECT s.id_estacion estacion,
                SUM(CASE WHEN c.fecha_fin<:desde THEN c.litros_reales ELSE 0 END) anterior_l,
                SUM(CASE WHEN c.fecha_fin>=:desde THEN c.litros_reales ELSE 0 END) actual_l

          FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
          JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
          WHERE 1=1 AND s.estado='COMPLETADA'
       AND c.fecha_fin>=CAST(:desde AS DATE)-(CAST(:hasta AS DATE)-CAST(:desde AS DATE))
              AND c.fecha_fin<:hasta GROUP BY s.id_estacion)
);
```

## Integrante 3 · Fiscalización

### 7. Compras superiores al doble de la capacidad en 24 horas

SOLICITUD_CARGA, CARGA_COMBUSTIBLE y VEHICULO. Se leen cargas completadas desde 24 horas antes del inicio y se cuentan cierres dentro del intervalo que superan estrictamente el doble de la capacidad nominal. La ventana incluye ambos extremos. Permite revisar abastecimientos repetidos. Un vehículo puede generar varias detecciones y el filtro territorial restringe también la ventana previa.

```sql
SELECT COUNT(*) AS valor FROM (
  SELECT placa, fecha_fin, litros_24h, capacidad_tanque_l, id_carga FROM (
              SELECT v.placa,c.fecha_fin,v.capacidad_tanque_l,c.id_carga,
              SUM(c.litros_reales) OVER (PARTITION BY v.id_vehiculo ORDER BY c.fecha_fin
                  RANGE BETWEEN INTERVAL '1' DAY PRECEDING AND CURRENT ROW) litros_24h

          FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
          JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
          WHERE 1=1 AND s.estado='COMPLETADA'
       AND c.fecha_fin>=:desde-INTERVAL '1' DAY AND c.fecha_fin<:hasta
          ) WHERE fecha_fin>=:desde AND litros_24h>2*capacidad_tanque_l
);
```

### 8. Trayectos incompatibles registrados

ALERTA. Solo cuenta registros TRAYECTO_INCOMPATIBLE por fecha de detección, incluso si después se resolvieron. Permite revisar la evidencia de cada alerta. Una carga sin alerta aporta cero. La ausencia de registros puede reflejar falta de coordenadas o de evaluación.

```sql
SELECT COUNT(*) AS valor FROM (
  SELECT a.id_alerta,a.id_vehiculo,a.descripcion,a.fecha_deteccion FROM alerta a WHERE 1=1 AND a.fecha_deteccion>=:desde AND a.fecha_deteccion<:hasta AND a.tipo='TRAYECTO_INCOMPATIBLE'
);
```

### 9. Alertas por tipo, gravedad y estado

ALERTA. Agrupa por tipo, severidad y estado actual y filtra por fecha de detección. El total permite dimensionar casos y el detalle orienta la priorización de pendientes graves. El estado puede cambiar después del período. Incluye los trayectos del indicador 8, por lo que los dos totales se solapan.

```sql
SELECT NVL(SUM(alertas),0) AS valor FROM (
  SELECT a.tipo,a.severidad,a.estado,COUNT(*) AS alertas FROM alerta a WHERE 1=1 AND a.fecha_deteccion>=:desde AND a.fecha_deteccion<:hasta AND 1=1 GROUP BY a.tipo,a.severidad,a.estado
);
```

El reporte complementario `consumo_esperado` queda incompleto hasta disponer de kilometraje y rendimiento fiables. Está fuera de los nueve indicadores.
