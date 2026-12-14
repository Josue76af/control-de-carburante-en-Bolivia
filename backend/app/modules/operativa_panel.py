from app.core.access import LOCAL_TODAY, operation_scope, owner_id, station_scope


def secciones(cursor, user, estacion=None, departamento="", municipio="", combustible=""):
    role = user["roles"][0]
    sections = []

    def query(title, sql, params, path, empty="Sin registros en este alcance."):
        from app.database.oracle import rows
        cursor.execute(sql,params)
        sections.append({"titulo":title,"filas":rows(cursor),"destino":path,"vacio":empty})

    scoped, binds = station_scope(user,"e.id_estacion")
    for column, key, value in (("e.id_estacion","estacion",estacion),("e.departamento","departamento",departamento),("e.municipio","municipio",municipio)):
        if value:
            scoped+=f" AND {column}=:{key}"
            binds[key]=value
    if role=="OPERADOR":
        query("Mangueras de mi estación",f"""SELECT e.nombre estacion,s.codigo surtidor,m.codigo manguera,
            f.nombre combustible,m.estado,t.saldo_estimado_l litros FROM estacion_servicio e
            JOIN surtidor s ON s.id_estacion=e.id_estacion JOIN manguera m ON m.id_surtidor=s.id_surtidor
            JOIN tanque_estacion t ON t.id_tanque=m.id_tanque AND t.id_estacion=e.id_estacion
            JOIN tipo_combustible f ON f.id_combustible=t.id_combustible
            WHERE {scoped} AND (:fuel IS NULL OR f.codigo=:fuel)
            ORDER BY e.codigo,s.codigo,m.codigo FETCH FIRST 20 ROWS ONLY""",{**binds,"fuel":combustible or None},"cargas")
        query("Alertas operativas del turno",f"""SELECT s.codigo_operacion,s.estado,s.motivo_rechazo FROM solicitud_carga s
            JOIN estacion_servicio e ON e.id_estacion=s.id_estacion WHERE {scoped} AND s.id_operador=:operador
            AND s.estado IN ('PENDIENTE','RECHAZADA') AND s.fecha_hora>=CAST({LOCAL_TODAY} AS TIMESTAMP)+INTERVAL '4' HOUR
            ORDER BY s.fecha_hora DESC FETCH FIRST 10 ROWS ONLY""",{**binds,"operador":user["id_usuario"]},"cargas")
    if role=="ADMIN_ESTACION":
        query("Últimas recepciones", f"""SELECT e.nombre estacion,t.codigo tanque,r.fecha_hora,r.litros_recibidos litros
            FROM recepcion_combustible r JOIN tanque_estacion t ON t.id_tanque=r.id_tanque
            JOIN estacion_servicio e ON e.id_estacion=t.id_estacion WHERE {scoped}
            ORDER BY r.fecha_hora DESC,r.id_recepcion DESC FETCH FIRST 5 ROWS ONLY""",binds,"inventario")
        query("Operadores asignados", f"""SELECT DISTINCT e.nombre estacion,u.nombre_completo operador,u.estado
            FROM estacion_servicio e JOIN asignacion_estacion a ON a.id_estacion=e.id_estacion
            JOIN usuario_sistema u ON u.id_usuario=a.id_usuario JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
            JOIN rol r ON r.id_rol=ur.id_rol WHERE {scoped} AND u.estado='ACTIVO' AND r.nombre='OPERADOR'
            AND a.fecha_inicio<={LOCAL_TODAY} AND (a.fecha_fin IS NULL OR a.fecha_fin>{LOCAL_TODAY})
            ORDER BY estacion,operador FETCH FIRST 20 ROWS ONLY""",binds,"reportes?tipo=operadores")
    if role in ("SUPERVISOR","ADMIN_ESTACION","ADMIN_CENTRAL"):
        query("Disponibilidad por estación y combustible",f"""SELECT e.nombre estacion,f.nombre combustible,
            SUM(t.saldo_estimado_l) saldo_l,ROUND(100*SUM(t.saldo_estimado_l)/NULLIF(SUM(t.capacidad_max_l),0),1) porcentaje
            FROM estacion_servicio e JOIN tanque_estacion t ON t.id_estacion=e.id_estacion
            JOIN tipo_combustible f ON f.id_combustible=t.id_combustible
            WHERE {scoped} AND (:fuel IS NULL OR f.codigo=:fuel) AND t.estado='ACTIVO'
            GROUP BY e.nombre,f.nombre ORDER BY porcentaje,e.nombre FETCH FIRST 10 ROWS ONLY""",
            {**binds,"fuel":combustible or None},"inventario")
        query("Incidencias recientes",f"""SELECT e.nombre estacion,a.tipo,a.severidad,a.estado,a.fecha_deteccion
            FROM alerta a JOIN estacion_servicio e ON e.id_estacion=a.id_estacion WHERE {scoped}
            ORDER BY a.fecha_deteccion DESC,a.id_alerta DESC FETCH FIRST 5 ROWS ONLY""",binds,"alertas")
    if role=="AUDITOR":
        query("Actividad funcional por usuario",f"""SELECT u.usuario,a.objeto,a.accion,COUNT(*) eventos,MAX(a.fecha_hora) ultimo_evento
            FROM auditoria_funcional a JOIN carga_combustible c ON a.objeto='CARGA_COMBUSTIBLE' AND a.id_registro=TO_CHAR(c.id_carga)
            JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
            LEFT JOIN usuario_sistema u ON u.id_usuario=a.id_usuario WHERE {scoped}
            GROUP BY u.usuario,a.objeto,a.accion ORDER BY eventos DESC FETCH FIRST 10 ROWS ONLY""",binds,"auditoria")
    if role=="PROPIETARIO":
        query("Mis vehículos", """SELECT v.placa,v.marca,v.modelo,CASE WHEN EXISTS (SELECT 1 FROM habilitacion_vehiculo h
            WHERE h.id_vehiculo=v.id_vehiculo AND h.id_persona=v.id_persona AND h.habilitado_desde<=SYSTIMESTAMP
            AND (h.habilitado_hasta IS NULL OR h.habilitado_hasta>SYSTIMESTAMP)) THEN 'Vigente' ELSE 'Sin habilitación' END habilitacion
            FROM vehiculo v WHERE v.id_persona=:persona ORDER BY v.placa FETCH FIRST 20 ROWS ONLY""",
            {"persona":owner_id(user)},"vehiculos")
    return sections
