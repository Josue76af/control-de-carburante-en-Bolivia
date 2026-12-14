"""Indicadores de situación actual, además del volumen del período elegido."""
from app.core.access import LOCAL_TODAY, operation_scope, owner_id, station_scope


def situacion(cursor, user):
    role = user["roles"][0]
    result = []

    def add(title, statement, binds, unit, path):
        cursor.execute(statement, binds)
        value, = cursor.fetchone()
        if value is not None:
            result.append(dict(titulo=title, valor=value, unidad=unit, destino=path))

    if role == "PROPIETARIO":
        binds = {"persona": owner_id(user)}
        add("Vehículos registrados", "SELECT COUNT(*) FROM vehiculo WHERE id_persona=:persona", binds, "", "vehiculos")
        add("Reclamos abiertos", "SELECT COUNT(*) FROM reclamo WHERE id_persona=:persona AND estado IN ('ABIERTO','EN_REVISION')",
            binds, "", "reclamos")
    elif role == "OPERADOR":
        scope, params = station_scope(user, "t.id_estacion")
        add("Reservas activas", f"""SELECT COUNT(*) FROM web_reserva_carga r JOIN tanque_estacion t ON t.id_tanque=r.id_tanque WHERE {scope}
            AND r.id_operador=:operador AND r.estado='AUTORIZADA' AND r.vence_en>SYSTIMESTAMP""",
            {**params, "operador": user["id_usuario"]}, "", "cargas")
        op, args = operation_scope(user)
        for state, label in (("RECHAZADA","Cargas rechazadas hoy"),("PENDIENTE","Solicitudes pendientes hoy")):
            add(label,f"""SELECT COUNT(*) FROM solicitud_carga s WHERE {op} AND s.estado=:estado
                AND s.fecha_hora>=CAST({LOCAL_TODAY} AS TIMESTAMP)+INTERVAL '4' HOUR
                AND s.fecha_hora<CAST({LOCAL_TODAY}+1 AS TIMESTAMP)+INTERVAL '4' HOUR""",
                {**args,"estado":state},"","cargas")
    elif role in ("ADMIN_ESTACION", "SUPERVISOR"):
        scope, params = station_scope(user, "t.id_estacion")
        add("Existencias en tanques activos", f"SELECT SUM(t.saldo_estimado_l) FROM tanque_estacion t WHERE {scope} AND t.estado='ACTIVO'",
            params, "L", "inventario")
        add("Capacidad disponible", f"SELECT SUM(t.capacidad_max_l-t.saldo_estimado_l) FROM tanque_estacion t WHERE {scope} AND t.estado='ACTIVO'",
            params, "L", "inventario")
    elif role == "ADMIN_CENTRAL":
        add("Propietarios registrados", "SELECT COUNT(*) FROM persona", {}, "", "reportes?tipo=concentracion")
        add("Vehículos registrados", "SELECT COUNT(*) FROM vehiculo", {}, "", "reportes?tipo=vehiculos")
        add("Vehículos con bloqueo vigente","""SELECT COUNT(DISTINCT v.id_vehiculo) FROM vehiculo v JOIN bloqueo b
            ON b.id_vehiculo=v.id_vehiculo OR b.id_persona=v.id_persona
            WHERE b.fecha_inicio<=SYSTIMESTAMP AND (b.fecha_fin IS NULL OR b.fecha_fin>SYSTIMESTAMP)""",{},"","alertas")
    if role in ("ADMIN_CENTRAL","AUDITOR","SUPERVISOR","ADMIN_ESTACION"):
        scope, params = station_scope(user, "a.id_estacion")
        add("Alertas por atender", f"SELECT COUNT(*) FROM alerta a WHERE {scope} AND a.estado IN ('PENDIENTE','EN_REVISION')",
            params, "", "alertas")
    if role == "AUDITOR":
        scope, params = station_scope(user, "s.id_estacion")
        add("Eventos de auditoría de cargas", f"""SELECT COUNT(*) FROM auditoria_funcional a
            JOIN carga_combustible c ON a.objeto='CARGA_COMBUSTIBLE' AND a.id_registro=TO_CHAR(c.id_carga)
            JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud WHERE {scope}""", params, "", "auditoria")
    return result
