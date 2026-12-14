from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.access import LOCAL_TODAY, operation_scope, owner_id, require_roles, station_scope
from app.database.oracle import connection, rows
from app.modules.auth import current_user
from app.modules.panel import situacion
from app.modules.operativa_panel import secciones

router = APIRouter(tags=["Consultas"])
User = Annotated[dict, Depends(current_user)]


class Pagination:
    def __init__(self, pagina: Annotated[int, Query(ge=1)] = 1,
                 limite: Annotated[int, Query(ge=1, le=100)] = 15,
                 buscar: Annotated[str, Query(max_length=80)] = "",
                 ordenar: Annotated[str, Query(max_length=40)] = "", direccion: Literal["asc","desc"] = "asc"):
        self.sort = ordenar
        self.direction = direccion
        self.offset = (pagina - 1) * limite
        self.limit = limite
        self.search = buscar.strip().lower() or None


Page = Annotated[Pagination, Depends()]


def page_result(cursor, columns, source, where, order, params, pagination):
    binds = {**params, "busqueda": pagination.search}
    cursor.execute(f"SELECT COUNT(*) FROM {source} WHERE {where}", binds)
    total, = cursor.fetchone()
    # Solo los alias públicos de la proyección fija pueden controlar el orden.
    allowed = {field.strip().split()[-1].split(".")[-1].lower(): pos
               for pos, field in enumerate(columns.split(","), 1)}
    if pagination.sort in allowed and pagination.sort.isidentifier():
        order = f"{allowed[pagination.sort]} {pagination.direction}, {order}"
    cursor.execute(f"""
        SELECT {columns} FROM {source} WHERE {where}
        ORDER BY {order} OFFSET :desplazamiento ROWS FETCH NEXT :limite ROWS ONLY
    """, {**binds, "desplazamiento": pagination.offset, "limite": pagination.limit})
    return {"items": rows(cursor), "total": total}


@router.get("/estaciones")
def stations(user: User, pagination: Page):
    if user["roles"][0] == "PROPIETARIO":
        # Propietarios localizan estaciones activas sin datos internos de operación.
        scope, params = "e.estado='ACTIVA'", {}
    else:
        scope, params = station_scope(user, "e.id_estacion")
    with connection() as db:
        return page_result(
            db.cursor(), "e.id_estacion, e.codigo, e.nombre, e.departamento, e.municipio, e.estado, e.latitud, e.longitud",
            "estacion_servicio e",
            f"""{scope} AND (:busqueda IS NULL OR INSTR(
              LOWER(e.codigo || ' ' || e.nombre || ' ' || e.departamento || ' ' || e.municipio || ' ' || e.estado), :busqueda
            )>0)""",
            "e.nombre, e.id_estacion", params, pagination,
        )


@router.get("/inventario")
def inventory(user: User, pagination: Page):
    require_roles(user, "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR")
    scope, params = station_scope(user, "e.id_estacion")
    with connection() as db:
        return page_result(
            db.cursor(), """t.id_tanque, e.nombre AS estacion, t.codigo,
                f.nombre AS combustible, t.saldo_estimado_l, t.capacidad_max_l, t.estado""",
            """tanque_estacion t JOIN estacion_servicio e ON e.id_estacion=t.id_estacion
                JOIN tipo_combustible f ON f.id_combustible=t.id_combustible""",
            f"""{scope} AND (:busqueda IS NULL OR INSTR(
                LOWER(e.nombre || ' ' || t.codigo || ' ' || f.nombre || ' ' || t.estado), :busqueda
            )>0)""",
            "e.nombre, t.codigo, t.id_tanque", params, pagination,
        )


@router.get("/alertas")
def alerts(user: User, pagination: Page):
    require_roles(user, "PROPIETARIO", "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR")
    if user["roles"][0] == "PROPIETARIO":
        scope, params = "a.id_persona=:persona", {"persona": owner_id(user)}
    else:
        scope, params = station_scope(user, "a.id_estacion")
    with connection() as db:
        return page_result(
            db.cursor(), """a.id_alerta, a.id_alerta AS numero_alerta, a.tipo, a.severidad,
                a.descripcion, a.estado, a.fecha_deteccion""", "alerta a",
            f"""{scope} AND (:busqueda IS NULL OR INSTR(
                LOWER(a.id_alerta || ' ' || a.tipo || ' ' || a.severidad || ' ' || a.estado), :busqueda
            )>0)""", "a.fecha_deteccion DESC, a.id_alerta DESC", params, pagination,
        )


@router.get("/auditoria")
def audit(user: User, pagination: Page, usuario: Annotated[int | None,Query(gt=0)]=None,
          objeto: Annotated[str,Query(max_length=128)]="", accion: Annotated[str,Query(max_length=30)]="",
          estacion: Annotated[int | None,Query(gt=0)]=None, desde: date | None=None, hasta: date | None=None):
    require_roles(user, "ADMIN_CENTRAL", "AUDITOR")
    # Auditoría antigua carece de estación en el evento. Solo la administración
    # central puede consultar eventos sin vínculo inequívoco a una carga.
    scope, params = station_scope(user, "s.id_estacion")
    for column,key,value in (("a.id_usuario","usuario",usuario),("a.objeto","objeto",objeto.upper()),
                             ("a.accion","accion",accion.upper()),("s.id_estacion","estacion",estacion)):
        if value:
            scope += f" AND {column}=:{key}"
            params[key]=value
    if desde and hasta and hasta<desde:
        raise HTTPException(422,"La fecha final debe ser posterior a la inicial.")
    if desde:
        scope+=" AND a.fecha_hora>=CAST(:desde AS TIMESTAMP)+INTERVAL '4' HOUR"
        params["desde"]=desde
    if hasta:
        scope+=" AND a.fecha_hora<CAST(:hasta AS TIMESTAMP)+INTERVAL '4' HOUR"
        params["hasta"]=hasta+timedelta(days=1)
    with connection() as db:
        return page_result(
            db.cursor(), """a.id_auditoria, a.id_usuario, a.accion, a.objeto,
                a.id_registro, a.rol_aplicacion, a.motivo_evento, a.fecha_hora""",
            """auditoria_funcional a LEFT JOIN carga_combustible c
                ON a.objeto='CARGA_COMBUSTIBLE' AND a.id_registro=TO_CHAR(c.id_carga)
                LEFT JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud""",
            f"""{scope} AND (:busqueda IS NULL OR INSTR(
                   LOWER(a.accion || ' ' || a.objeto || ' ' || a.id_registro), :busqueda
                )>0)""", "a.fecha_hora DESC, a.id_auditoria DESC", params, pagination,
        )


@router.get("/resumen")
def summary(user: User, dias: Annotated[int, Query(ge=1, le=366)] = 7, hasta: date | None = None,
            estacion: Annotated[int | None, Query(gt=0)] = None,
            departamento: Annotated[str, Query(max_length=80)] = "",
            municipio: Annotated[str, Query(max_length=100)] = "",
            combustible: Annotated[str, Query(max_length=40)] = ""):
    scope, params = operation_scope(user)
    today = datetime.now(ZoneInfo("America/La_Paz")).date()
    end = hasta or today
    if end > today:
        raise HTTPException(422, "La fecha final debe ser de hoy o anterior.")
    start = end - timedelta(days=dias-1)
    for column, key, value in (("s.id_estacion","estacion",estacion),("e.departamento","departamento",departamento),
                               ("e.municipio","municipio",municipio),("f.codigo","combustible",combustible)):
        if value:
            scope += f" AND {column}=:{key}"
            params[key] = value
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"""
            SELECT to_char(TRUNC(c.fecha_fin-INTERVAL '4' HOUR), 'YYYY-MM-DD') AS fecha,
                   SUM(c.litros_reales) AS litros, COUNT(*) AS operaciones,
                   SUM(c.monto_total_bs) AS monto
              FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
              JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
              JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
              JOIN tipo_combustible f ON f.id_combustible=v.id_combustible
             WHERE {scope} AND s.estado='COMPLETADA'
               AND c.fecha_fin>=CAST(:inicio AS TIMESTAMP)+INTERVAL '4' HOUR
               AND c.fecha_fin<CAST(:fin AS TIMESTAMP)+INTERVAL '4' HOUR
             GROUP BY TRUNC(c.fecha_fin-INTERVAL '4' HOUR) ORDER BY TRUNC(c.fecha_fin-INTERVAL '4' HOUR)
        """, {**params, "inicio": start-timedelta(days=dias), "fin": end+timedelta(days=1)})
        series = rows(cursor)
        boundary = start.isoformat()
        previous = [r for r in series if r["fecha"] < boundary]
        series = [r for r in series if r["fecha"] >= boundary]
        indicators = [
            {"titulo": f"Cargas completadas en {dias} días", "valor": sum(row["operaciones"] for row in series)},
            {"titulo": f"Litros despachados en {dias} días", "valor": sum(row["litros"] for row in series), "unidad": "L"},
            {"titulo": f"Monto en {dias} días", "valor": sum(row["monto"] for row in series), "unidad": "Bs"},
        ]
        for indicator, field in zip(indicators, ("operaciones","litros","monto")):
            indicator["anterior"] = sum(r[field] for r in previous)
        role = user["roles"][0]
        if role == "PROPIETARIO":
            cursor.execute(f"""
                SELECT litros_asignados-litros_consumidos FROM cupo_semanal
                 WHERE id_persona=:id AND fecha_inicio_semana=TRUNC({LOCAL_TODAY}, 'IW')
            """, id=owner_id(user))
            quota = cursor.fetchone()
            if quota:
                indicators.append({"titulo": f"Saldo del cupo semanal", "valor": quota[0], "unidad": "L", "destino":"cupo"})
        else:
            stations, station_params = station_scope(user, "e.id_estacion")
            cursor.execute(f"SELECT COUNT(*) FROM estacion_servicio e WHERE {stations} AND e.estado='ACTIVA'", station_params)
            indicators.append({"titulo": "Estaciones activas", "valor": cursor.fetchone()[0], "destino":"estaciones"})
        grouping = {"PROPIETARIO": ("Consumo por vehículo","v.placa"), "OPERADOR": ("Litros por manguera","TO_CHAR(s.id_manguera)"),
                    "ADMIN_ESTACION": ("Ventas por operador","u.usuario"), "SUPERVISOR": ("Estaciones por volumen","e.nombre"),
                    "ADMIN_CENTRAL": ("Volumen por departamento","e.departamento"), "AUDITOR": ("Operaciones por estación","e.nombre")}
        title, dimension = grouping[role]
        cursor.execute(f"""SELECT {dimension} categoria, SUM(c.litros_reales) litros, COUNT(*) operaciones,
                   SUM(c.monto_total_bs) monto_bs,
                   ROUND(100*RATIO_TO_REPORT(SUM(c.litros_reales)) OVER (),2) porcentaje
            FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
            JOIN estacion_servicio e ON e.id_estacion=s.id_estacion JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
            JOIN tipo_combustible f ON f.id_combustible=v.id_combustible JOIN usuario_sistema u ON u.id_usuario=s.id_operador
            WHERE {scope} AND s.estado='COMPLETADA' AND c.fecha_fin>=CAST(:inicio AS TIMESTAMP)+INTERVAL '4' HOUR
              AND c.fecha_fin<CAST(:fin AS TIMESTAMP)+INTERVAL '4' HOUR GROUP BY {dimension}
            ORDER BY litros DESC,categoria FETCH FIRST 20 ROWS ONLY""",
            {**params,"inicio":start,"fin":end+timedelta(days=1)})
        groups = rows(cursor)
        if role in ("ADMIN_CENTRAL","PROPIETARIO"):
            cursor.execute(f"""SELECT NVL(SUM(CASE WHEN d.tarifa_aplicada='SUBVENCIONADO' THEN d.litros END),0),
                NVL(SUM(CASE WHEN d.tarifa_aplicada='INTERNACIONAL' THEN d.litros END),0),
                CASE WHEN COUNT(CASE WHEN d.tarifa_aplicada='SUBVENCIONADO' AND ref.precio_litro IS NULL THEN 1 END)=0
                  THEN NVL(SUM(CASE WHEN d.tarifa_aplicada='SUBVENCIONADO' THEN
                    ROUND(d.litros*ref.precio_litro,2)-d.subtotal_bs END),0) END
                FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
                JOIN detalle_carga d ON d.id_carga=c.id_carga JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
                JOIN estacion_servicio e ON e.id_estacion=s.id_estacion JOIN tipo_combustible f ON f.id_combustible=v.id_combustible
                OUTER APPLY (SELECT p.precio_litro FROM precio_combustible p WHERE p.id_combustible=v.id_combustible
                    AND p.tarifa='INTERNACIONAL' AND p.vigencia_desde<=TRUNC(c.fecha_fin-INTERVAL '4' HOUR)
                    AND (p.vigencia_hasta IS NULL OR p.vigencia_hasta>TRUNC(c.fecha_fin-INTERVAL '4' HOUR))
                    ORDER BY p.vigencia_desde DESC,p.id_precio DESC FETCH FIRST 1 ROW ONLY) ref
                WHERE {scope} AND s.estado='COMPLETADA'
                AND c.fecha_fin>=CAST(:inicio AS TIMESTAMP)+INTERVAL '4' HOUR
                AND c.fecha_fin<CAST(:fin AS TIMESTAMP)+INTERVAL '4' HOUR""",
                {**params,"inicio":start,"fin":end+timedelta(days=1)})
            subsidized, international, savings = cursor.fetchone()
            for title, amount, unit in (("Litros subvencionados",subsidized,"L"),("Litros internacionales",international,"L"),
                                        ("Ahorro estimado por subvención",savings,"Bs")):
                if amount is not None:
                    indicators.append({"titulo":title,"valor":amount,"unidad":unit,"operaciones":True})

        return {"secciones": secciones(cursor,user,estacion,departamento,municipio,combustible),"distribucion": {"titulo":title,"filas":groups},"indicadores": indicators + situacion(cursor, user), "serie": [
            {"fecha": row["fecha"], "litros": row["litros"]} for row in series
        ]}


@router.get("/actividad")
def actividad(user: User, pagination: Page, desde: date | None = None, hasta: date | None = None,
              estacion: Annotated[int | None, Query(gt=0)] = None, placa: Annotated[str, Query(max_length=15)] = "",
              departamento: Annotated[str, Query(max_length=80)] = "", municipio: Annotated[str, Query(max_length=100)] = "",
              combustible: Annotated[str, Query(max_length=40)] = ""):
    end = hasta or datetime.now(ZoneInfo("America/La_Paz")).date()
    start = desde or end-timedelta(days=6)
    if start>end or (end-start).days>366:
        raise HTTPException(422,"Seleccione un período de hasta 367 días.")
    scope, binds = operation_scope(user)
    for col, key, value in (("s.id_estacion","estacion",estacion),("v.placa","placa",placa.upper()),
                            ("e.departamento","departamento",departamento),("e.municipio","municipio",municipio),
                            ("f.codigo","combustible",combustible)):
        if value:
            scope += f" AND {col}=:{key}"
            binds[key] = value
    with connection() as db:
        return page_result(db.cursor(),"""s.codigo_operacion,v.placa,e.nombre AS estacion,f.nombre AS combustible,
              c.litros_reales,c.monto_total_bs,c.fecha_fin""",
            """solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
               JOIN estacion_servicio e ON e.id_estacion=s.id_estacion JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
               JOIN tipo_combustible f ON f.id_combustible=v.id_combustible""",
            f"""{scope} AND s.estado='COMPLETADA' AND c.fecha_fin>=CAST(:inicio AS TIMESTAMP)+INTERVAL '4' HOUR
               AND c.fecha_fin<CAST(:fin AS TIMESTAMP)+INTERVAL '4' HOUR AND (:busqueda IS NULL OR
               INSTR(LOWER(s.codigo_operacion||' '||v.placa||' '||e.nombre),:busqueda)>0)""",
            "c.fecha_fin DESC,c.id_carga DESC",{**binds,"inicio":start,"fin":end+timedelta(days=1)},pagination)


@router.get("/inventario/{tanque}/historial")
def historial_tanque(tanque: int, user: User, pagination: Page):
    require_roles(user,"ADMIN_ESTACION","SUPERVISOR","ADMIN_CENTRAL","AUDITOR")
    scope, binds = station_scope(user,"t.id_estacion")
    source = """(SELECT id_tanque,fecha_hora,tipo,litros,id_movimiento referencia FROM movimiento_inventario
                  UNION ALL SELECT id_tanque,fecha_hora,'MEDICION',saldo_fisico_l,id_medicion FROM medicion_inventario
                  UNION ALL SELECT m.id_tanque,a.fecha_deteccion,'ALERTA · '||a.tipo,NULL,a.id_alerta
                    FROM alerta a JOIN solicitud_carga s ON s.id_solicitud=a.id_solicitud AND s.id_estacion=a.id_estacion
                    JOIN manguera m ON m.id_manguera=s.id_manguera
                  UNION ALL SELECT i.id_tanque,a.fecha_deteccion,'ALERTA · '||a.tipo,NULL,a.id_alerta
                    FROM medicion_inventario i JOIN tanque_estacion t ON t.id_tanque=i.id_tanque
                    JOIN alerta a ON a.id_estacion=t.id_estacion AND a.tipo='DIFERENCIA_INVENTARIO' AND a.id_solicitud IS NULL
                    AND EXISTS (SELECT 1 FROM auditoria_funcional evento WHERE evento.objeto='ALERTA' AND evento.accion='INSERT'
                       AND evento.id_registro=TO_CHAR(a.id_alerta)
                       AND JSON_VALUE(evento.valor_despues,'$.medicion' RETURNING NUMBER NULL ON ERROR)=i.id_medicion)) h
                  JOIN tanque_estacion t ON t.id_tanque=h.id_tanque"""
    with connection() as db:
        return page_result(db.cursor(),"h.fecha_hora,h.tipo,h.litros,h.referencia",source,
            f"{scope} AND t.id_tanque=:tanque AND (:busqueda IS NULL OR INSTR(LOWER(h.tipo),:busqueda)>0)",
            "h.fecha_hora DESC,h.tipo,h.referencia",{**binds,"tanque":tanque},pagination)
