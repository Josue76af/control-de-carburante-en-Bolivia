from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.access import LOCAL_TODAY, operation_scope, owner_id, require_roles, station_scope
from app.database.oracle import connection, rows
from app.modules.auth import current_user
from app.modules.panel import situacion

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
def audit(user: User, pagination: Page):
    require_roles(user, "ADMIN_CENTRAL", "AUDITOR")
    # Auditoría antigua carece de estación en el evento. Solo la administración
    # central puede consultar eventos sin vínculo inequívoco a una carga.
    scope, params = station_scope(user, "s.id_estacion")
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
                indicators.append({"titulo": f"Saldo del cupo semanal", "valor": quota[0], "unidad": "L"})
        else:
            stations, station_params = station_scope(user, "e.id_estacion")
            cursor.execute(f"SELECT COUNT(*) FROM estacion_servicio e WHERE {stations} AND e.estado='ACTIVA'", station_params)
            indicators.append({"titulo": f"Estaciones activas", "valor": cursor.fetchone()[0]})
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
        return {"distribucion": {"titulo":title,"filas":groups},"indicadores": indicators + situacion(cursor, user), "serie": [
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
                  UNION ALL SELECT id_tanque,fecha_hora,'MEDICION',saldo_fisico_l,id_medicion FROM medicion_inventario) h
                  JOIN tanque_estacion t ON t.id_tanque=h.id_tanque"""
    with connection() as db:
        return page_result(db.cursor(),"h.fecha_hora,h.tipo,h.litros,h.referencia",source,
            f"{scope} AND t.id_tanque=:tanque AND (:busqueda IS NULL OR INSTR(LOWER(h.tipo),:busqueda)>0)",
            "h.fecha_hora DESC,h.tipo,h.referencia",{**binds,"tanque":tanque},pagination)
