from decimal import Decimal
from io import BytesIO
from math import asin, cos, radians, sin, sqrt
import re
import secrets
from typing import Literal
from urllib.parse import quote

import oracledb
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field, field_validator

from app.core.access import operation_scope, require_roles, station_scope
from app.core.fechas import hora_boliviana
from app.core.settings import settings
from app.database.oracle import connection, rows
from app.modules.consultas import User
from app.modules.operaciones import Form, change

router = APIRouter(prefix="/pos", tags=["Abastecimiento académico"])
Tariff = Literal["HUELLA_SIMULADA", "ALTERNATIVA_SIMULADA", "NO_VERIFICADA"]
ZERO = Decimal("0")


class QuoteRequest(Form):
    placa: str = Field(pattern=r"^[0-9]{4}[A-Z]{3}$")
    rfid: str = Field(pattern=r"^[0-9A-F]{8}$")
    ci: str = Field(pattern=r"^[0-9]{8}$")
    id_manguera: int = Field(gt=0)
    litros: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    evidencia: Tariff

    @field_validator("placa", "rfid", mode="before")
    @classmethod
    def uppercase_identifier(cls, value):
        return value.upper() if isinstance(value, str) else value


class AuthorizeRequest(QuoteRequest):
    codigo: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9-]+$")


class DispenseRequest(Form):
    litros_reales: Decimal = Field(gt=0, max_digits=8, decimal_places=2)


def operator_simulation(user):
    require_roles(user, "OPERADOR")
    if not settings.oracle_simulation_enabled:
        raise HTTPException(503, "El adaptador biométrico de demostración está deshabilitado")


@router.get("/vehiculos")
def buscar_vehiculo(user: User, q: str = Query(min_length=2, max_length=8)):
    operator_simulation(user)
    scope, params = station_scope(user, "e.id_estacion")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"""
            SELECT v.placa, v.marca, v.modelo, v.id_combustible,
                   p.nombres||' '||p.apellidos propietario
            FROM vehiculo v JOIN persona p ON p.id_persona=v.id_persona
            WHERE v.semilla_num IS NOT NULL AND p.semilla_num IS NOT NULL
              AND (INSTR(v.placa,:q)>0 OR v.rfid=:q)
              AND EXISTS (SELECT 1 FROM estacion_servicio e WHERE e.estado='ACTIVA'
                          AND e.semilla_num IS NOT NULL AND {scope})
            ORDER BY v.placa FETCH FIRST 10 ROWS ONLY
        """, q=q.upper(), **params)
        return rows(cursor)


def lock_resources(cursor, person, tank):
    cursor.execute("SELECT id_persona FROM persona WHERE id_persona=:id FOR UPDATE", id=person)
    if cursor.fetchone() is None:
        raise HTTPException(404, "Propietario no encontrado")
    cursor.execute("SELECT saldo_estimado_l FROM tanque_estacion WHERE id_tanque=:id FOR UPDATE", id=tank)
    current = cursor.fetchone()
    if current is None:
        raise HTTPException(404, "Tanque no encontrado")
    return Decimal(str(current[0]))


def identifiers(cursor, body, user):
    if body.evidencia == "NO_VERIFICADA":
        raise HTTPException(422, "La identidad del comprador no está verificada")
    scope, params = station_scope(user, "t.id_estacion")
    cursor.execute(f"""
        SELECT p.id_persona,v.id_vehiculo,t.id_tanque
          FROM vehiculo v JOIN persona p ON p.id_persona=v.id_persona
          CROSS JOIN manguera m JOIN tanque_estacion t ON t.id_tanque=m.id_tanque
          JOIN estacion_servicio e ON e.id_estacion=t.id_estacion
         WHERE UPPER(TRIM(v.placa))=UPPER(:placa) AND UPPER(TRIM(v.rfid))=UPPER(:rfid)
           AND UPPER(p.ci)=UPPER(:ci) AND m.id_manguera=:manguera AND {scope}
           AND p.semilla_num IS NOT NULL AND v.semilla_num IS NOT NULL AND e.semilla_num IS NOT NULL
    """, placa=body.placa, rfid=body.rfid, ci=body.ci, manguera=body.id_manguera, **params)
    match = cursor.fetchone()
    if not match:
        raise HTTPException(404, "Datos de identificación o equipo de demostración no encontrados en su alcance")
    return match


def hold_inventory(cursor, tank, available, requested, exclude_code):
    cursor.execute("""
        SELECT NVL(SUM(litros),0) FROM web_reserva_carga
         WHERE id_tanque=:tanque AND estado='AUTORIZADA' AND vence_en>SYSTIMESTAMP
           AND codigo<>:codigo
    """, tanque=tank, codigo=exclude_code)
    held, = cursor.fetchone()
    if requested > available - Decimal(str(held)):
        raise HTTPException(409, "Inventario disponible insuficiente considerando las reservas")


def get_load(cursor, load_id):
    cursor.execute("""
        SELECT c.id_carga,c.litros_reales,c.monto_total_bs,c.fecha_fin,
               s.codigo_operacion,s.litros_solicitados,s.id_estacion,s.id_persona,s.id_vehiculo,
               e.nombre AS estacion,v.placa,u.nombre_completo AS operador
          FROM carga_combustible c JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud
          JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
          JOIN usuario_sistema u ON u.id_usuario=s.id_operador
          JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
         WHERE c.id_carga=:id
    """, id=load_id)
    data = rows(cursor)[0]
    cursor.execute("""
        SELECT tarifa_aplicada,litros,precio_unitario_bs,subtotal_bs
          FROM detalle_carga WHERE id_carga=:id ORDER BY id_detalle
    """, id=load_id)
    data["detalles"] = rows(cursor)
    for key in ("id_persona", "id_vehiculo", "id_estacion"):
        data.pop(key)
    return data


def register(cursor, person, vehicle, nozzle, operator, liters, code, evidence, requested):
    request_id = cursor.var(oracledb.NUMBER)
    load_id = cursor.var(oracledb.NUMBER)
    try:
        cursor.callproc("PRC_M3_REGISTRAR_CARGA", [
            person, vehicle, nozzle, operator, liters, code, request_id, load_id,
            int(evidence == "HUELLA_SIMULADA"), requested,
        ])
    except oracledb.DatabaseError as error:
        match = re.search(r"ORA-207(\d\d): ([^\n]+)", str(error))
        if not match:
            raise
        status = {"04": 409, "11": 403, "14": 409}.get(match.group(1), 422)
        raise HTTPException(status, match.group(2)) from None
    return int(request_id.getvalue()), int(load_id.getvalue())


def calculate_quote(cursor, body, user, person, vehicle):
    cursor.execute("SAVEPOINT vista_previa")
    _, load_id = register(cursor, person, vehicle, body.id_manguera, user["id_usuario"],
                          body.litros, "PREVIEW-" + secrets.token_hex(16), body.evidencia, body.litros)
    load = get_load(cursor, load_id)
    cursor.execute("ROLLBACK TO vista_previa")
    return {"aprobada": True, "monto_total_bs": load["monto_total_bs"], "detalles": load["detalles"],
            "validaciones": ["Identidad simulada", "Vehículo", "Equipo", "Inventario", "Tarifas"]}


def read_reservation(cursor, code, user_id, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    cursor.execute("""
        SELECT id_persona,id_vehiculo,id_tanque,id_manguera,litros,evidencia,litros_sub,tarifa_sub,
               tarifa_int,estado,id_carga,
               CASE WHEN vence_en>SYSTIMESTAMP THEN 1 ELSE 0 END AS vigente,
               TO_CHAR(vence_en AT TIME ZONE 'America/La_Paz','YYYY-MM-DD"T"HH24:MI:SSTZH:TZM') AS vence_en
          FROM web_reserva_carga WHERE codigo=:codigo AND id_operador=:operador
    """ + suffix, codigo=code, operador=user_id)
    result = rows(cursor)
    return result[0] if result else None


def chosen_prices(quote):
    by_tariff = {item["tarifa_aplicada"]: item for item in quote["detalles"]}
    subsidy = by_tariff.get("SUBVENCIONADO", {})
    foreign = by_tariff.get("INTERNACIONAL", {})
    return subsidy.get("litros", 0), subsidy.get("precio_unitario_bs"), foreign.get("precio_unitario_bs")


@router.post("/estimar")
def preview(body: QuoteRequest, user: User):
    operator_simulation(user)
    with connection() as db:
        cursor = db.cursor()
        person, vehicle, tank = identifiers(cursor, body, user)
        available = lock_resources(cursor, person, tank)
        hold_inventory(cursor, tank, available, body.litros, "-")
        return calculate_quote(cursor, body, user, person, vehicle)


@router.post("/autorizar", status_code=201)
def authorize(body: AuthorizeRequest, request: Request, user: User):
    operator_simulation(user)
    with connection() as db:
        cursor = db.cursor()
        person, vehicle, tank = identifiers(cursor, body, user)
        available = lock_resources(cursor, person, tank)
        previous = read_reservation(cursor, body.codigo, user["id_usuario"])
        if previous:
            same = (previous["id_persona"], previous["id_vehiculo"], previous["id_manguera"], previous["evidencia"])
            if (same != (person, vehicle, body.id_manguera, body.evidencia)
                    or Decimal(str(previous["litros"])) != body.litros):
                raise HTTPException(409, "El código ya está asociado a otros datos")
            if previous["estado"] != "AUTORIZADA" or not previous["vigente"]:
                raise HTTPException(409, "El código corresponde a una reserva cerrada o vencida")
            return {"codigo": body.codigo, "vence_en": previous["vence_en"], "estado": "AUTORIZADA"}
        cursor.execute("""
            SELECT COUNT(*) FROM web_reserva_carga WHERE id_persona=:id AND estado='AUTORIZADA'
                AND vence_en>SYSTIMESTAMP
        """, id=person)
        if cursor.fetchone()[0]:
            raise HTTPException(409, "La persona ya tiene una reserva de abastecimiento activa")
        hold_inventory(cursor, tank, available, body.litros, body.codigo)
        quote = calculate_quote(cursor, body, user, person, vehicle)
        subsidized, price_sub, price_int = chosen_prices(quote)
        cursor.setinputsizes(sub=oracledb.NUMBER, inter=oracledb.NUMBER)
        try:
            cursor.execute("""
                INSERT INTO web_reserva_carga
                    (codigo,id_persona,id_vehiculo,id_tanque,id_manguera,id_operador,litros,evidencia,
                     tarifa_sub,tarifa_int,litros_sub,vence_en)
                VALUES (:codigo,:persona,:vehiculo,:tanque,:manguera,:operador,:litros,:evidencia,
                    :sub,:inter,:subvencion,
                    LEAST(SYSTIMESTAMP+INTERVAL '5' MINUTE,
                          FROM_TZ(CAST(TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))+1
                            AS TIMESTAMP), 'America/La_Paz')))
            """, codigo=body.codigo, persona=person, vehiculo=vehicle, tanque=tank, manguera=body.id_manguera,
                operador=user["id_usuario"], litros=body.litros, evidencia=body.evidencia,
                sub=price_sub, inter=price_int, subvencion=subsidized)
        except oracledb.IntegrityError as error:
            if error.args[0].code != 1:
                raise
            raise HTTPException(409, "El código de operación ya existe") from None
        reservation = read_reservation(cursor, body.codigo, user["id_usuario"])
        change(cursor, request, user, "INSERT", "WEB_RESERVA_CARGA", body.codigo,
               updated={"litros": body.litros, "evidencia": body.evidencia, "vence_en": reservation["vence_en"]})
        db.commit()
        return {**quote, "codigo": body.codigo, "vence_en": reservation["vence_en"], "estado": "AUTORIZADA"}


def enforce_reserved_price(load, reservation):
    actual = Decimal(str(load["litros_reales"]))
    subsidized, sub, international = chosen_prices(load)
    equal_subsidy = Decimal(str(subsidized)) == min(actual, Decimal(str(reservation["litros_sub"])))
    if (not equal_subsidy or (sub is not None and sub != reservation["tarifa_sub"])
            or (international is not None and international != reservation["tarifa_int"])):
        raise HTTPException(409, "Las tarifas o el cupo cambiaron. Revise la operación antes de conciliación.")


def distance_km(a_lat, a_lon, b_lat, b_lon):
    a_lat, a_lon, b_lat, b_lon = map(radians, (a_lat, a_lon, b_lat, b_lon))
    term = sin((b_lat-a_lat)/2)**2 + cos(a_lat)*cos(b_lat)*sin((b_lon-a_lon)/2)**2
    return 6371.0088 * 2 * asin(sqrt(max(0, min(1, term))))


def detect_risks(cursor, request_id, load_id, request, user):
    cursor.execute("""
        SELECT s.id_persona,s.id_vehiculo,s.id_estacion,v.capacidad_tanque_l,e.latitud,e.longitud,c.fecha_fin
          FROM solicitud_carga s JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
          JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
          JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
         WHERE s.id_solicitud=:id
    """, id=request_id)
    person, vehicle, station, capacity, latitude, longitude, finished = cursor.fetchone()
    cursor.execute("""
        SELECT e.latitud,e.longitud,c.fecha_fin
          FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
          JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
         WHERE s.id_vehiculo=:veh AND s.estado='COMPLETADA' AND c.id_carga<>:id AND c.fecha_fin<=:fin
         ORDER BY c.fecha_fin DESC,c.id_carga DESC FETCH FIRST 1 ROW ONLY
    """, veh=vehicle, id=load_id, fin=finished)
    prior = cursor.fetchone()
    flags = []
    if prior:
        seconds = (finished - prior[2]).total_seconds()
        if seconds < 180:
            flags.append(("FRECUENCIA_CARGA", "MEDIA", "Dos cargas con menos de tres minutos de diferencia"))
        if all(value is not None for value in (latitude, longitude, prior[0], prior[1])):
            km = distance_km(latitude, longitude, prior[0], prior[1])
            if km > 1 and km > 120 * seconds / 3600:
                flags.append(("TRAYECTO_INCOMPATIBLE", "ALTA", "Trayecto supera la referencia académica de 120 km/h"))
        else:
            cursor.execute("""
                INSERT INTO validacion_carga(id_solicitud,regla,resultado,detalle)
                VALUES (:solicitud,'TRAYECTO','APROBADA','Evaluación insuficiente por falta de coordenadas')
            """, solicitud=request_id)
    cursor.execute("""
        SELECT SUM(c.litros_reales)
          FROM solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
         WHERE s.id_vehiculo=:veh AND s.estado='COMPLETADA'
           AND c.fecha_fin>CAST(:fin AS TIMESTAMP)-INTERVAL '24' HOUR AND c.fecha_fin<=:fin
    """, veh=vehicle, fin=finished)
    accumulated, = cursor.fetchone()
    if Decimal(str(accumulated or 0)) > 2 * Decimal(str(capacity)):
        flags.append(("CAPACIDAD_24_HORAS", "ALTA", "Litros en 24 horas superiores al doble de la capacidad nominal"))
    for kind, severity, detail in flags:
        alert = cursor.var(oracledb.NUMBER)
        cursor.execute("""
            INSERT INTO alerta(id_solicitud,id_persona,id_vehiculo,id_estacion,tipo,severidad,descripcion)
            VALUES (:sol,:persona,:veh,:est,:tipo,:severidad,:descripcion)
            RETURNING id_alerta INTO :alerta
        """, sol=request_id, persona=person, veh=vehicle, est=station,
            tipo=kind, severidad=severity, descripcion=detail, alerta=alert)
        alert_id = int(alert.getvalue()[0])
        cursor.execute("""
            INSERT INTO historial_alerta(id_alerta,id_usuario,estado_nuevo,observacion)
            VALUES (:id,:usuario,'PENDIENTE',:detalle)
        """, id=alert_id, usuario=user["id_usuario"], detalle=detail)
        change(cursor, request, user, "INSERT", "ALERTA", alert_id,
               updated={"solicitud": request_id, "tipo": kind, "severidad": severity})


@router.post("/{codigo}/confirmar")
def finish(codigo: str, body: DispenseRequest, request: Request, user: User):
    operator_simulation(user)
    with connection() as db:
        cursor = db.cursor()
        initial = read_reservation(cursor, codigo, user["id_usuario"])
        if not initial:
            raise HTTPException(404, "Reserva no encontrada")
        available = lock_resources(cursor, initial["id_persona"], initial["id_tanque"])
        reservation = read_reservation(cursor, codigo, user["id_usuario"], lock=True)
        if reservation["estado"] == "COMPLETADA":
            result = get_load(cursor, reservation["id_carga"])
            if Decimal(str(result["litros_reales"])) != body.litros_reales:
                raise HTTPException(409, "La operación ya fue completada con un volumen distinto")
            return {**result, "confirmada": True, "validaciones": ["Operación registrada"]}
        if reservation["estado"] != "AUTORIZADA" or not reservation["vigente"]:
            raise HTTPException(409, "La reserva está cancelada o ha vencido")
        requested = Decimal(str(reservation["litros"]))
        if body.litros_reales > requested:
            raise HTTPException(422, "Los litros dispensados superan lo autorizado")
        hold_inventory(cursor, reservation["id_tanque"], available, body.litros_reales, codigo)
        request_id, load_id = register(cursor, reservation["id_persona"], reservation["id_vehiculo"],
                                               reservation["id_manguera"], user["id_usuario"],
                                               body.litros_reales, codigo, reservation["evidencia"], requested)
        load = get_load(cursor, load_id)
        enforce_reserved_price(load, reservation)
        cursor.execute("""
            INSERT INTO validacion_carga(id_solicitud,regla,resultado,detalle)
            VALUES (:solicitud,'IDENTIDAD','APROBADA',:detalle)
        """, solicitud=request_id, detalle=reservation["evidencia"])
        detect_risks(cursor, request_id, load_id, request, user)
        cursor.execute("""
            UPDATE web_reserva_carga SET estado='COMPLETADA',id_carga=:id WHERE codigo=:codigo
        """, id=load_id, codigo=codigo)
        change(cursor, request, user, "INSERT", "CARGA_COMBUSTIBLE", load_id,
               updated={"operacion": codigo, "litros_solicitados": requested, "litros_reales": body.litros_reales})
        db.commit()
        return {**load, "confirmada": True, "validaciones": ["Identidad simulada", "Cupo e inventario registrados"]}


@router.post("/{codigo}/cancelar")
def cancel(codigo: str, request: Request, user: User):
    operator_simulation(user)
    with connection() as db:
        cursor = db.cursor()
        reservation = read_reservation(cursor, codigo, user["id_usuario"], lock=True)
        if not reservation:
            raise HTTPException(404, "Reserva no encontrada")
        if reservation["estado"] == "COMPLETADA":
            raise HTTPException(409, "Una carga completada requiere una operación compensatoria")
        if reservation["estado"] != "CANCELADA":
            cursor.execute("UPDATE web_reserva_carga SET estado='CANCELADA' WHERE codigo=:codigo", codigo=codigo)
            change(cursor, request, user, "UPDATE", "WEB_RESERVA_CARGA", codigo,
                   previous={"estado": "AUTORIZADA"}, updated={"estado": "CANCELADA"})
            db.commit()
    return {"estado": "CANCELADA"}



@router.get("/comprobantes/{codigo}")
def receipt(codigo: str, user: User):
    scope, params = operation_scope(user)
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"""
            SELECT c.id_carga FROM carga_combustible c JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud
             WHERE s.codigo_operacion=:codigo AND s.estado='COMPLETADA' AND {scope}
        """, codigo=codigo, **params)
        load = cursor.fetchone()
        if not load:
            raise HTTPException(404, "Comprobante no encontrado")
        return get_load(cursor, load[0])


def receipt_pdf(data):
    import qrcode
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A5
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    file = BytesIO()
    page = canvas.Canvas(file, pagesize=A5)
    page.setTitle("SIGES-BO · Comprobante de abastecimiento")
    page.setFillColor(colors.HexColor("#146c79"))
    page.setFont("Helvetica-Bold", 17)
    page.drawString(28, 545, "SIGES-BO")
    page.setFillColor(colors.HexColor("#0f2335"))
    lines = [
        "Comprobante de abastecimiento",
        f'Código {data["codigo_operacion"]}',
        f'Fecha {hora_boliviana(data["fecha_fin"])} (Bolivia)',
        f'Estación {data["estacion"]}',
        f'Operador {data["operador"]}',
        f'Vehículo {data["placa"]}',
        f'Litros despachados {data["litros_reales"]}',
    ]
    page.setFont("Helvetica", 10)
    y = 520
    for line in lines:
        page.drawString(28, y, line[:83])
        y -= 17
    for row in data["detalles"]:
        page.drawString(28, y, f'{row["tarifa_aplicada"]} · {row["litros"]} L · '
                        f'{row["precio_unitario_bs"]} Bs/L · {row["subtotal_bs"]} Bs')
        y -= 17
    page.setFont("Helvetica-Bold", 12)
    page.drawString(28, y - 12, f'Total Bs {data["monto_total_bs"]:.2f}')
    page.setFont("Helvetica", 9)
    page.drawString(28, y - 31, "Comprobante interno · Pago simulado")
    origin = settings.allowed_origin.rstrip("/")
    code = quote(data["codigo_operacion"], safe="")
    qr = qrcode.make(f"{origin}/app/comprobantes/{code}")
    raster = BytesIO()
    qr.save(raster, format="PNG")
    raster.seek(0)
    page.drawImage(ImageReader(raster), 22, y - 148, width=100, height=100)
    page.showPage()
    page.save()
    return file.getvalue()


@router.get("/comprobantes/{codigo}/pdf")
def download_receipt(codigo: str, user: User):
    data = receipt(codigo, user)
    return Response(receipt_pdf(data), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="comprobante-siges.pdf"'})
