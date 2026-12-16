from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import csv
from io import BytesIO, StringIO
from typing import Annotated, Literal
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response

from app.core.access import operation_scope, owner_id, require_roles, station_scope
from app.core.fechas import hora_boliviana
from app.database.oracle import connection, rows
from app.modules.consultas import User
from app.modules.indicadores import consulta_indicador

router = APIRouter(prefix="/reportes", tags=["Reportes"])
ZONE = ZoneInfo("America/La_Paz")
MANAGEMENT = ("ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR")
CARGAS = """solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
            JOIN estacion_servicio e ON e.id_estacion=s.id_estacion"""
ESTACION = "e.id_estacion"
OP = "operaciones"
PERIOD = "periodo"
EXPORT_LIMIT = 5000


@dataclass(frozen=True)
class Report:
    title: str
    select: str
    source: str
    timestamp: str
    scope: str
    group: str = ""
    condition: str = "1=1"
    roles: tuple[str, ...] = MANAGEMENT


def aggregate(title, group, source=CARGAS, timestamp="c.fecha_fin"):
    group_select = f"{group} AS categoria," if group else ""
    return Report(title, f"""{group_select} COUNT(*) AS cargas,
                 SUM(c.litros_reales) AS litros,SUM(c.monto_total_bs) AS monto_bs""",
                  source, timestamp, OP, group, "s.estado='COMPLETADA'")


REPORTS = {
    "consumo": aggregate("Consumo nacional de carburantes", ""),
    "departamentos": aggregate("Consumo por departamento", "e.departamento"),
    "estaciones": aggregate("Consumo por estación", "e.codigo || ' · ' || e.nombre"),
    "categorias": aggregate("Consumo por categoría vehicular","v.tipo_vehiculo",
        CARGAS + " JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo"),
    "cilindradas": aggregate("Litros adquiridos por cilindrada (cc)","NVL(TO_CHAR(v.cilindrada_cc),'Sin dato')",
        CARGAS + " JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo"),
    "combustibles": aggregate("Consumo por combustible", "f.nombre",
        CARGAS + " JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo JOIN tipo_combustible f ON f.id_combustible=v.id_combustible"),
    "tarifas": Report("Litros por tarifa", "d.tarifa_aplicada AS tarifa, SUM(d.litros) AS litros,SUM(d.subtotal_bs) AS monto_bs",
        CARGAS + " JOIN detalle_carga d ON d.id_carga=c.id_carga", "c.fecha_fin", OP, "d.tarifa_aplicada",
        "s.estado='COMPLETADA'"),
    "cupos": Report("Utilización del cupo semanal", """TO_CHAR(c.fecha_inicio_semana,'DD/MM/YYYY') AS semana,
        COUNT(*) AS cupos,SUM(c.litros_asignados) AS litros_asignados,SUM(c.litros_consumidos) AS litros_consumidos,
        ROUND(100*SUM(c.litros_consumidos)/NULLIF(SUM(c.litros_asignados),0),2) AS porcentaje""",
        "cupo_semanal c", "c.fecha_inicio_semana", PERIOD, "c.fecha_inicio_semana",
        roles=("ADMIN_CENTRAL","PROPIETARIO")),
    "ventas": Report("Ventas y montos por día", """TO_CHAR(TRUNC(c.fecha_fin-INTERVAL '4' HOUR),'DD/MM/YYYY') categoria,
        COUNT(*) cargas,SUM(c.litros_reales) litros,SUM(c.monto_total_bs) monto_bs""", CARGAS, "c.fecha_fin", OP,
        "TRUNC(c.fecha_fin-INTERVAL '4' HOUR)", "s.estado='COMPLETADA'"),
    "rechazos": Report("Solicitudes rechazadas", "e.nombre AS estacion,NVL(s.motivo_rechazo,'Sin motivo') AS motivo,COUNT(*) AS rechazos",
        "solicitud_carga s JOIN estacion_servicio e ON e.id_estacion=s.id_estacion", "s.fecha_hora", OP,
        "e.nombre,NVL(s.motivo_rechazo,'Sin motivo')", "s.estado='RECHAZADA'"),
    "alertas": Report("Alertas y anomalías", "a.tipo,a.severidad,a.estado,COUNT(*) AS alertas",
        "alerta a", "a.fecha_deteccion", "a.id_estacion", "a.tipo,a.severidad,a.estado"),
    "recepciones": Report("Recepciones e inventario", "e.nombre AS estacion,t.codigo AS tanque,COUNT(*) AS recepciones,SUM(r.litros_recibidos) AS litros",
        """recepcion_combustible r JOIN tanque_estacion t ON t.id_tanque=r.id_tanque
           JOIN estacion_servicio e ON e.id_estacion=t.id_estacion""", "r.fecha_hora", ESTACION, "e.nombre,t.codigo"),
    "diferencias": Report("Diferencias de inventario", "a.id_alerta AS numero_alerta,a.descripcion,a.estado,a.fecha_deteccion",
        "alerta a", "a.fecha_deteccion", "a.id_estacion", condition="a.tipo IN ('DIFERENCIA_INVENTARIO','DEMO_SIGES_DIFERENCIA')"),
    "operadores": aggregate("Abastecimientos por operador", "u.usuario",
        CARGAS + " JOIN usuario_sistema u ON u.id_usuario=s.id_operador"),
    "vehiculos": Report("Historial por vehículo", "v.placa,s.codigo_operacion,e.nombre AS estacion,c.litros_reales,c.monto_total_bs,c.fecha_fin",
        CARGAS + " JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo", "c.fecha_fin", OP, condition="s.estado='COMPLETADA'",
        roles=(*MANAGEMENT, "PROPIETARIO", "OPERADOR")),
    "auditoria": Report("Auditoría y trazabilidad", "a.accion,a.objeto,a.id_registro,a.rol_aplicacion,a.motivo_evento,a.fecha_hora",
        """auditoria_funcional a LEFT JOIN carga_combustible c
           ON a.objeto='CARGA_COMBUSTIBLE' AND a.id_registro=TO_CHAR(c.id_carga)
           LEFT JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud""", "a.fecha_hora", "s.id_estacion",
        roles=("ADMIN_CENTRAL","AUDITOR")),
    "reclamos": Report("Reclamos por estado", "r.tipo,r.estado,COUNT(*) AS reclamos",
        "reclamo r", "r.fecha_registro", "r.id_estacion", "r.tipo,r.estado",
        roles=("ADMIN_ESTACION","ADMIN_CENTRAL")),
    "proveedores": Report("Recepciones por proveedor", "l.proveedor,COUNT(*) AS recepciones,SUM(r.litros_recibidos) AS litros",
        """recepcion_combustible r JOIN lote_combustible l ON l.id_lote=r.id_lote
           JOIN tanque_estacion t ON t.id_tanque=r.id_tanque""", "r.fecha_hora", "t.id_estacion", "l.proveedor"),
}
REPORTS["consumo"] = Report(**{**vars(REPORTS["consumo"]), "roles": ("ADMIN_CENTRAL",)})


for key, title in {
    "capacidad24": "Vehículos sobre el doble de su capacidad en 24 horas",
    "concentracion": "Concentración de compras por propietario",
    "balance": "Entradas, salidas y saldo actual por tanque",
    "autonomia": "Autonomía estimada por estación",
    "incrementos": "Variación del volumen frente al período anterior",
    "consumo_esperado": "Consumo esperado · Incompleto por falta de kilometraje",
}.items():
    REPORTS[key] = Report(title, "", "", "", OP)
REPORTS["trayectos"] = Report("Trayectos incompatibles detectados", "a.id_alerta,a.id_vehiculo,a.descripcion,a.fecha_deteccion",
    "alerta a", "a.fecha_deteccion", "a.id_estacion", condition="a.tipo='TRAYECTO_INCOMPATIBLE'")


def report_scope(report, user):
    if report.scope == OP:
        return operation_scope(user)
    if report.scope == PERIOD:
        if user["roles"][0] == "PROPIETARIO":
            return "c.id_persona=:persona", {"persona": owner_id(user)}
        return "1=1", {}
    return station_scope(user, report.scope)


def interval(start, end):
    today = datetime.now(ZONE).date()
    start = start or today - timedelta(days=6)
    end = end or today
    if end < start or (end - start).days > 366 or end > today:
        raise HTTPException(422, "Seleccione un período válido de hasta 367 días, sin fechas futuras.")
    return start, end


def report_sql(kind, user, start, end, plate=None, estacion=None):
    report = REPORTS.get(kind)
    if report is None:
        raise HTTPException(404, "Reporte desconocido")
    require_roles(user, *report.roles)
    scope, params = report_scope(report, user)
    if estacion is not None:
        if kind not in PROJECT or report.scope == PERIOD:
            raise HTTPException(422, "Este reporte no admite desglose por estación.")
        column = "s.id_estacion" if report.scope == OP else report.scope
        scope = f"({scope}) AND {column}=:estacion"
        params["estacion"] = estacion
    begin = datetime.combine(start, time.min, ZONE)
    finish = datetime.combine(end + timedelta(days=1), time.min, ZONE)
    if report.scope != PERIOD:
        begin, finish = begin.astimezone(timezone.utc), finish.astimezone(timezone.utc)
    binds = {**params, "desde": begin.replace(tzinfo=None), "hasta": finish.replace(tzinfo=None)}
    if kind == "vehiculos" and plate:
        scope = f"{scope} AND UPPER(TRIM(v.placa))=UPPER(:placa)"
        binds["placa"] = plate.strip()
    period = f"{report.timestamp}>=:desde AND {report.timestamp}<:hasta"
    statement = f"SELECT {report.select} FROM {report.source} WHERE {scope} AND {period} AND {report.condition}"
    if report.group:
        statement += f" GROUP BY {report.group}"
    order = report.group or ("1" if kind == "consumo" else f"{report.timestamp} DESC,2")
    custom = consulta_indicador(kind, user, estacion)
    if custom:
        statement, scope_binds = custom
        binds = {**scope_binds, "desde": binds["desde"], "hasta": binds["hasta"]}
        order = {"concentracion": "litros DESC, propietario", "capacidad24": "fecha_fin DESC, placa, id_carga",
                 "balance": "id_estacion,id_tanque"}.get(kind, "1")
    if kind == "trayectos":
        order = "a.fecha_deteccion DESC,a.id_alerta"
    return statement, binds, order


def check_station(cursor, user, estacion):
    if estacion is None:
        return
    scope, params = station_scope(user, "e.id_estacion")
    cursor.execute(f"SELECT 1 FROM estacion_servicio e WHERE e.id_estacion=:estacion AND {scope}",
                   {**params, "estacion": estacion})
    if not cursor.fetchone():
        raise HTTPException(403, "Estación fuera de su alcance.")


def read_report(kind, user, start, end, offset, limit, plate=None, count=True, estacion=None):
    statement, binds, order = report_sql(kind, user, start, end, plate, estacion)
    with connection() as db:
        cursor = db.cursor()
        check_station(cursor, user, estacion)
        total = None
        paged = statement
        window_total = count and kind != "vehiculos"
        if count and not window_total:
            cursor.execute(f"SELECT COUNT(*) FROM ({statement})", binds)
            total, = cursor.fetchone()
        if window_total:
            # Añadir el total a las filas ya agrupadas evita repetir la consulta.
            head = statement.upper().index("SELECT") + len("SELECT")
            paged = statement[:head] + " COUNT(*) OVER () AS siges_total, " + statement[head:]
        page_order = "2" if window_total and order == "1" else order.replace("DESC,2","DESC,3") if window_total else order
        cursor.execute(f"{paged} ORDER BY {page_order} OFFSET :offset ROWS FETCH NEXT :limite ROWS ONLY",
                       {**binds, "offset": offset, "limite": limit})
        columns = [column.name.lower() for column in cursor.description]
        data = rows(cursor)
        if window_total:
            columns.remove("siges_total")
            total = data[0]["siges_total"] if data else 0
            for row in data:
                row.pop("siges_total")
            if not data and offset:
                cursor.execute(f"SELECT COUNT(*) FROM ({statement})", binds)
                total, = cursor.fetchone()
        return REPORTS[kind].title, columns, data, total


@dataclass(frozen=True)
class Metric:
    expression: str
    label: str
    unit: str


PROJECT = {
    "cupos": Metric("ROUND(100*SUM(litros_consumidos)/NULLIF(SUM(litros_asignados),0),2)", "Cupo utilizado", "%"),
    "concentracion": Metric("MAX(porcentaje)", "Mayor participación de un propietario", "%"),
    "cilindradas": Metric("SUM(litros)", "Litros adquiridos por cilindrada", "L"),
    "balance": Metric("SUM(recibido_l-vendido_l)", "Entradas menos salidas de tanques", "L"),
    "autonomia": Metric("MIN(dias_estimados)", "Menor autonomía estimada", "días"),
    "incrementos": Metric("SUM(CASE WHEN evaluacion='REVISAR' THEN 1 WHEN anterior_l>0 THEN 0 END)",
                          "Aumento de volumen de al menos 50 %", "estaciones"),
    "capacidad24": Metric("COUNT(*)", "Cargas que superan dos tanques en 24 h", "cargas"),
    "trayectos": Metric("COUNT(*)", "Trayectos incompatibles registrados", "alertas"),
    "alertas": Metric("NVL(SUM(alertas),0)", "Alertas por tipo, gravedad y estado", "alertas"),
}

Station = Annotated[int | None, Query(gt=0)]


@router.get("/proyecto")
def project(user: User, desde: date | None = None, hasta: date | None = None, estacion: Station = None):
    require_roles(user, *MANAGEMENT)
    start, end = interval(desde, hasta)
    items = []
    with connection() as db:
        cursor = db.cursor()
        check_station(cursor, user, estacion)
        for number, (kind, metric) in enumerate(PROJECT.items(), 1):
            if user["roles"][0] not in REPORTS[kind].roles:
                continue
            item = dict(id=kind, numero=number, titulo=metric.label, unidad=metric.unit, valor=None)
            items.append(item)
            if kind == "cupos" and estacion is not None:
                item["aviso"] = "Cupo por persona, sin desglose por estación."
                continue
            sql, binds, _ = report_sql(kind, user, start, end, estacion=estacion)
            if kind == "cilindradas":
                cursor.execute(f"""SELECT categoria, litros, SUM(litros) OVER () total FROM ({sql})
                    ORDER BY litros DESC,categoria FETCH FIRST 5 ROWS ONLY""", binds)
                groups = rows(cursor)
                item["valor"] = groups[0]["total"] if groups else None
                item["grupos"] = groups
            else:
                cursor.execute(f"SELECT {metric.expression} AS valor FROM ({sql})", binds)
                item["valor"], = cursor.fetchone()
    return {"desde": start, "hasta": end, "items": items}


@router.get("")
def catalog(user: User):
    return [{"id": key, "titulo": item.title, "proyecto": key in PROJECT,
             "por_estacion": key in PROJECT and item.scope != PERIOD}
            for key, item in REPORTS.items() if user["roles"][0] in item.roles]


@router.get("/{tipo}")
def report(tipo: str, user: User, desde: date | None = None, hasta: date | None = None,
           estacion: Station = None,
           pagina: Annotated[int, Query(ge=1)] = 1, limite: Annotated[int, Query(ge=1, le=100)] = 20,
           placa: Annotated[str | None, Query(max_length=15)] = None):
    start, end = interval(desde, hasta)
    title, columns, data, total = read_report(tipo, user, start, end, (pagina - 1) * limite, limite, placa, estacion=estacion)
    return {"titulo": title, "columnas": columns, "items": data, "total": total, "desde": start, "hasta": end}


def printable(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return hora_boliviana(value)
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def format_export(kind, title, columns, data, start, end):
    rows_out = [[printable(row[column]) for column in columns] for row in data]
    if kind == "csv":
        stream = StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows_out)
        return stream.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8"
    stream = BytesIO()
    if kind == "xlsx":
        from openpyxl import Workbook

        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet("SIGES-BO")
        sheet.append([title])
        sheet.append([printable(start), printable(end)])
        sheet.append(columns)
        for row in rows_out:
            sheet.append(row)
        workbook.save(stream)
        return stream.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    document = SimpleDocTemplate(stream, pagesize=landscape(A4), title=title,
                                 leftMargin=28, rightMargin=28, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    cell_style = ParagraphStyle("SIGESCells", fontSize=7.5, leading=10, splitLongWords=True)
    header = [column.replace("_", " ").capitalize() for column in columns]
    entries = [[Paragraph(escape(str(cell)), cell_style) for cell in row] for row in [header, *rows_out]]
    table = LongTable(entries, colWidths=[document.width / len(header)] * len(header), repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#c9eee5")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f6fa")]),
    ]))
    document.build([Paragraph("SIGES-BO · " + escape(title), styles["Title"]),
                    Paragraph(f"Período {start:%d/%m/%Y} a {end:%d/%m/%Y} · Hora de Bolivia", styles["Normal"]),
                    Spacer(1, 12), table])
    return stream.getvalue(), "application/pdf"


@router.get("/{tipo}/exportar")
def export(tipo: str, formato: Literal["csv", "xlsx", "pdf"], user: User,
           estacion: Station = None,
           desde: date | None = None, hasta: date | None = None,
           placa: Annotated[str | None, Query(max_length=15)] = None):
    start, end = interval(desde, hasta)
    title, columns, data, _ = read_report(tipo, user, start, end, 0, EXPORT_LIMIT + 1, plate=placa, count=False, estacion=estacion)
    if len(data) > EXPORT_LIMIT:
        raise HTTPException(422, "La exportación supera 5.000 filas. Reduce el período o filtra por placa.")
    content, mime = format_export(formato, title, columns, data, start, end)
    return Response(content, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="siges-{tipo}-{start.isoformat()}.{formato}"',
    })
