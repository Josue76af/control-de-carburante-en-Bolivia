"""SQL de indicadores. Los alcances interpolados provienen de app.core.access."""
from app.core.access import operation_scope, station_scope


def consulta_indicador(tipo, user, estacion=None):
    if tipo not in {"capacidad24", "concentracion", "incrementos", "balance", "autonomia", "consumo_esperado"}:
        return None
    op, op_args = operation_scope(user)
    station, station_args = station_scope(user, "t.id_estacion")
    if estacion is not None:
        op = f"({op}) AND s.id_estacion=:estacion"
        station = f"({station}) AND t.id_estacion=:estacion"
        op_args["estacion"] = station_args["estacion"] = estacion
    operations = f"""
        FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
        JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
        WHERE {op} AND s.estado='COMPLETADA'
    """
    period = "c.fecha_fin>=:desde AND c.fecha_fin<:hasta"
    if tipo == "capacidad24":
        return f"""SELECT placa, fecha_fin, litros_24h, capacidad_tanque_l, id_carga FROM (
            SELECT v.placa,c.fecha_fin,v.capacidad_tanque_l,c.id_carga,
            SUM(c.litros_reales) OVER (PARTITION BY v.id_vehiculo ORDER BY c.fecha_fin
                RANGE BETWEEN INTERVAL '1' DAY PRECEDING AND CURRENT ROW) litros_24h
            {operations} AND c.fecha_fin>=:desde-INTERVAL '1' DAY AND c.fecha_fin<:hasta
        ) WHERE fecha_fin>=:desde AND litros_24h>2*capacidad_tanque_l""", op_args
    if tipo == "concentracion":
        return f"""SELECT s.id_persona AS propietario, COUNT(*) AS compras, SUM(c.litros_reales) litros,
            ROUND(100*RATIO_TO_REPORT(SUM(c.litros_reales)) OVER (),2) porcentaje
            {operations} AND {period} GROUP BY s.id_persona""", op_args
    if tipo == "incrementos":
        return f"""SELECT estacion, anterior_l, actual_l,
            ROUND(100*(actual_l-anterior_l)/NULLIF(anterior_l,0),2) variacion_pct,
            CASE WHEN anterior_l=0 THEN 'SIN BASE' WHEN actual_l>=1.5*anterior_l THEN 'REVISAR'
                 ELSE 'DENTRO DEL UMBRAL' END evaluacion FROM (
            SELECT s.id_estacion estacion,
              SUM(CASE WHEN c.fecha_fin<:desde THEN c.litros_reales ELSE 0 END) anterior_l,
              SUM(CASE WHEN c.fecha_fin>=:desde THEN c.litros_reales ELSE 0 END) actual_l
            {operations} AND c.fecha_fin>=CAST(:desde AS DATE)-(CAST(:hasta AS DATE)-CAST(:desde AS DATE))
            AND c.fecha_fin<:hasta GROUP BY s.id_estacion)""", op_args
    if tipo in ("balance", "autonomia"):
        # El saldo es el actual; el promedio diario usa todos los días del período.
        balance = f"""SELECT t.id_estacion, t.id_tanque, t.codigo tanque, t.saldo_estimado_l saldo_actual_l,
            NVL(SUM(CASE WHEN m.tipo='ENTRADA' THEN m.litros END),0) recibido_l,
            NVL(SUM(CASE WHEN m.tipo='SALIDA' THEN m.litros END),0) vendido_l
            FROM tanque_estacion t LEFT JOIN movimiento_inventario m ON m.id_tanque=t.id_tanque
              AND m.fecha_hora>=:desde AND m.fecha_hora<:hasta WHERE {station}
            GROUP BY t.id_estacion,t.id_tanque,t.codigo,t.saldo_estimado_l"""
        if tipo == "balance":
            return balance, station_args
        return f"""SELECT id_estacion, SUM(saldo_actual_l) saldo_actual_l,
            ROUND(SUM(saldo_actual_l)*(CAST(:hasta AS DATE)-CAST(:desde AS DATE))
            /NULLIF(SUM(vendido_l),0),2) dias_estimados FROM ({balance}) GROUP BY id_estacion""", station_args
    if tipo == "consumo_esperado":
        return f"""SELECT v.placa, SUM(c.litros_reales) litros_despachados,
            'Faltan kilómetros recorridos y consumo de referencia del vehículo' AS limitacion
            {operations} AND {period} GROUP BY v.placa""", op_args
