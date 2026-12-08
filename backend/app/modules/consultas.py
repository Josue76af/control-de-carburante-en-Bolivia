from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.access import LOCAL_TODAY, operation_scope, owner_id, require_roles, station_scope
from app.database.oracle import connection, rows
from app.modules.auth import current_user

router = APIRouter(tags=["Consultas"])
User = Annotated[dict, Depends(current_user)]


class Pagination:
    def __init__(self, pagina: Annotated[int, Query(ge=1)] = 1,
                 limite: Annotated[int, Query(ge=1, le=100)] = 15,
                 buscar: Annotated[str, Query(max_length=80)] = ""):
        self.offset = (pagina - 1) * limite
        self.limit = limite
        self.search = buscar.strip().lower() or None


Page = Annotated[Pagination, Depends()]


def page_result(cursor, columns, source, where, order, params, pagination):
    binds = {**params, "busqueda": pagination.search}
    cursor.execute(f"SELECT COUNT(*) FROM {source} WHERE {where}", binds)
    total, = cursor.fetchone()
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
                LOWER(a.tipo || ' ' || a.severidad || ' ' || a.estado), :busqueda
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
def summary(user: User):
    scope, params = operation_scope(user)
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"""
            SELECT to_char(TRUNC(c.fecha_fin), 'YYYY-MM-DD') AS fecha,
                   SUM(c.litros_reales) AS litros, COUNT(*) AS operaciones,
                   SUM(c.monto_total_bs) AS monto
              FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
             WHERE {scope} AND s.estado='COMPLETADA'
               AND c.fecha_fin>=CAST({LOCAL_TODAY}-6 AS TIMESTAMP)
               AND c.fecha_fin<CAST({LOCAL_TODAY}+1 AS TIMESTAMP)
             GROUP BY TRUNC(c.fecha_fin) ORDER BY TRUNC(c.fecha_fin)
        """, params)
        series = rows(cursor)
        indicators = [
            {"titulo": "Cargas completadas en 7 días", "valor": sum(row["operaciones"] for row in series)},
            {"titulo": "Litros despachados en 7 días", "valor": sum(row["litros"] for row in series), "unidad": "L"},
            {"titulo": "Monto en 7 días", "valor": sum(row["monto"] for row in series), "unidad": "Bs"},
        ]
        role = user["roles"][0]
        if role == "PROPIETARIO":
            cursor.execute(f"""
                SELECT litros_asignados-litros_consumidos FROM cupo_semanal
                 WHERE id_persona=:id AND fecha_inicio_semana=TRUNC({LOCAL_TODAY}, 'IW')
            """, id=owner_id(user))
            quota = cursor.fetchone()
            if quota:
                indicators.append({"titulo": "Saldo del cupo semanal", "valor": quota[0], "unidad": "L"})
        else:
            stations, station_params = station_scope(user, "e.id_estacion")
            cursor.execute(f"SELECT COUNT(*) FROM estacion_servicio e WHERE {stations} AND e.estado='ACTIVA'", station_params)
            indicators.append({"titulo": "Estaciones activas", "valor": cursor.fetchone()[0]})
        return {"indicadores": indicators, "serie": [
            {"fecha": row["fecha"], "litros": row["litros"]} for row in series
        ]}
