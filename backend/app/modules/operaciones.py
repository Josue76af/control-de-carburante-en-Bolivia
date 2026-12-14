from decimal import Decimal
import json
import re
from typing import Literal

import oracledb
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.core.access import owner_id, require_roles, station_scope
from app.database.oracle import connection, rows
from app.modules.auth import request_ip
from app.modules.consultas import Page, User, page_result

router = APIRouter(tags=["Inventario y fiscalización"])


class Form(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Reception(Form):
    id_tanque: int = Field(gt=0)
    id_lote: int = Field(gt=0)
    litros: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    documento: str = Field(min_length=1, max_length=80)


class Measurement(Form):
    id_tanque: int = Field(gt=0)
    saldo_fisico_l: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    observaciones: str | None = Field(None, max_length=250)


class Claim(Form):
    id_estacion: int = Field(gt=0)
    codigo_operacion: str | None = Field(None, max_length=80)
    tipo: Literal["CUPO", "CARGA", "ATENCION", "OTRO"]
    descripcion: str = Field(min_length=10, max_length=1000)


class ClaimDecision(Form):
    estado: Literal["EN_REVISION", "RESUELTO", "RECHAZADO"]
    motivo: str = Field(min_length=5, max_length=500)


class AlertDecision(Form):
    estado: Literal["EN_REVISION", "RESUELTA", "DESCARTADA"]
    motivo: str = Field(min_length=5, max_length=500)


def change(cursor, request, user, action, entity, key, previous=None, updated=None, reason=None):
    cursor.execute("""
        INSERT INTO auditoria_funcional
          (id_usuario,usuario_bd,accion,objeto,id_registro,valor_antes,valor_despues,rol_aplicacion,ip_origen,motivo_evento)
        VALUES (:usuario,USER,:accion,:objeto,:id,:anterior,:nuevo,:rol,:ip,:motivo)
    """, usuario=user["id_usuario"], accion=action, objeto=entity, id=str(key),
        anterior=json.dumps(previous, ensure_ascii=False, default=str) if previous is not None else None,
        nuevo=json.dumps(updated, ensure_ascii=False, default=str) if updated is not None else None,
        rol=user["roles"][0], ip=request_ip(request), motivo=reason)


@router.get("/inventario/opciones")
def inventory_options(user: User):
    require_roles(user, "ADMIN_ESTACION")
    scope, params = station_scope(user, "t.id_estacion")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"""
            SELECT t.id_tanque,t.codigo,t.id_combustible,e.nombre AS estacion
              FROM tanque_estacion t JOIN estacion_servicio e ON e.id_estacion=t.id_estacion
             WHERE {scope} AND t.estado='ACTIVO' AND e.estado='ACTIVA'
             ORDER BY e.nombre,t.codigo
        """, params)
        tanks = rows(cursor)
        cursor.execute(f"""
            SELECT l.id_lote,l.codigo_lote,l.proveedor,l.id_combustible FROM lote_combustible l
             WHERE l.proveedor IS NOT NULL
               AND EXISTS (
                SELECT 1 FROM tanque_estacion t JOIN estacion_servicio e ON e.id_estacion=t.id_estacion
                 WHERE {scope} AND t.id_combustible=l.id_combustible AND t.estado='ACTIVO' AND e.estado='ACTIVA'
               )
             ORDER BY l.fecha_lote DESC NULLS LAST,l.id_lote DESC FETCH FIRST 100 ROWS ONLY
        """, params)
        return {"tanques": tanks, "lotes": rows(cursor)}


@router.post("/inventario/recepciones", status_code=201)
def receive(body: Reception, request: Request, user: User):
    require_roles(user, "ADMIN_ESTACION")
    with connection() as db:
        cursor = db.cursor()
        try:
            cursor.callproc("PRC_M2_REGISTRAR_RECEPCION", [
                body.id_lote, body.id_tanque, user["id_usuario"], body.litros, body.documento,
            ])
        except oracledb.DatabaseError as error:
            match = re.search(r"ORA-206(0[1-8]): ([^\n]+)", str(error))
            if not match:
                raise
            status = {"04": 403, "05": 409, "06": 404}.get(match.group(1), 422)
            raise HTTPException(status, match.group(2)) from None
        cursor.execute("SELECT id_recepcion FROM recepcion_combustible WHERE numero_documento=:documento",
                       documento=body.documento)
        reception_id, = cursor.fetchone()
        change(cursor, request, user, "INSERT", "RECEPCION_COMBUSTIBLE", reception_id,
               updated={"tanque": body.id_tanque, "lote": body.id_lote, "litros": body.litros})
        db.commit()
        return {"id_recepcion": reception_id}


@router.post("/inventario/mediciones", status_code=201)
def measure(body: Measurement, request: Request, user: User):
    require_roles(user, "ADMIN_ESTACION")
    scope, params = station_scope(user, "t.id_estacion")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"""
            SELECT t.saldo_estimado_l,t.capacidad_max_l,t.id_estacion
              FROM tanque_estacion t JOIN estacion_servicio e ON t.id_estacion=e.id_estacion
             WHERE t.id_tanque=:id AND {scope} AND t.estado='ACTIVO' AND e.estado='ACTIVA'
             FOR UPDATE OF t.saldo_estimado_l
        """, id=body.id_tanque, **params)
        tank = cursor.fetchone()
        if not tank:
            raise HTTPException(404, "Tanque activo no encontrado en su alcance.")
        expected, capacity, station = tank
        expected = Decimal(str(expected))
        if body.saldo_fisico_l > Decimal(str(capacity)):
            raise HTTPException(422, "La medición excede la capacidad del tanque.")
        measured = cursor.var(oracledb.NUMBER)
        cursor.execute("""
            INSERT INTO medicion_inventario(id_tanque,id_usuario,saldo_fisico_l,observaciones)
            VALUES (:id,:usuario,:saldo,:observacion) RETURNING id_medicion INTO :medida
        """, id=body.id_tanque, usuario=user["id_usuario"], saldo=body.saldo_fisico_l,
            observacion=body.observaciones, medida=measured)
        measurement_id = int(measured.getvalue()[0])
        difference = body.saldo_fisico_l - expected
        threshold = max(Decimal("50"), expected * Decimal("0.01"))
        needs_alert = abs(difference) > threshold
        if needs_alert:
            alert = cursor.var(oracledb.NUMBER)
            cursor.execute("""
                INSERT INTO alerta(id_estacion,tipo,severidad,descripcion)
                VALUES (:estacion,'DIFERENCIA_INVENTARIO','MEDIA',:detalle)
                RETURNING id_alerta INTO :alerta
            """, estacion=station, alerta=alert,
                detalle=f"Medición {measurement_id}, tanque {body.id_tanque}: diferencia de {difference} L")
            alert_id = int(alert.getvalue()[0])
            cursor.execute("""
                INSERT INTO historial_alerta(id_alerta,id_usuario,estado_nuevo,observacion)
                VALUES (:alerta,:usuario,'PENDIENTE','Diferencia de inventario')
            """, alerta=alert_id, usuario=user["id_usuario"])
            change(cursor, request, user, "INSERT", "ALERTA", alert_id,
                   updated={"medicion": measurement_id, "diferencia": difference})
        change(cursor, request, user, "INSERT", "MEDICION_INVENTARIO", measurement_id,
               updated={"esperado": expected, "fisico": body.saldo_fisico_l, "umbral": threshold})
        db.commit()
        return {"id_medicion": measurement_id, "diferencia_l": difference, "alerta": needs_alert}


@router.get("/reclamos")
def claims(user: User, pagination: Page):
    require_roles(user, "PROPIETARIO", "ADMIN_ESTACION", "ADMIN_CENTRAL")
    if user["roles"][0] == "PROPIETARIO":
        scope, params = "r.id_persona=:persona", {"persona": owner_id(user)}
    else:
        scope, params = station_scope(user, "r.id_estacion")
    with connection() as db:
        return page_result(
            db.cursor(), """r.id_reclamo, r.id_reclamo AS numero_reclamo, r.tipo, r.estado,
                e.nombre AS estacion, s.codigo_operacion, r.descripcion, r.respuesta, r.fecha_registro, r.fecha_cierre""",
            """reclamo r JOIN estacion_servicio e ON e.id_estacion=r.id_estacion
               LEFT JOIN carga_combustible c ON c.id_carga=r.id_carga
               LEFT JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud""",
            f"""{scope} AND (:busqueda IS NULL OR INSTR(
                LOWER(TO_CHAR(r.id_reclamo) || ' ' || r.tipo || ' ' || r.estado || ' ' || e.nombre), :busqueda
            )>0)""",
            "r.fecha_registro DESC,r.id_reclamo DESC", params, pagination,
        )


@router.post("/reclamos", status_code=201)
def create_claim(body: Claim, request: Request, user: User):
    require_roles(user, "PROPIETARIO")
    person = owner_id(user)
    with connection() as db:
        cursor = db.cursor()
        if body.codigo_operacion:
            cursor.execute("""
                SELECT c.id_carga FROM carga_combustible c JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud
                 WHERE s.codigo_operacion=:codigo AND s.id_persona=:persona AND s.id_estacion=:estacion
            """, codigo=body.codigo_operacion, persona=person, estacion=body.id_estacion)
            load = cursor.fetchone()
            if not load:
                raise HTTPException(404, "Abastecimiento no encontrado para la estación seleccionada.")
            load_id = load[0]
        else:
            cursor.execute("SELECT 1 FROM estacion_servicio WHERE id_estacion=:id AND estado='ACTIVA'", id=body.id_estacion)
            if not cursor.fetchone():
                raise HTTPException(404, "Estación activa no encontrada.")
            load_id = None
        claim = cursor.var(oracledb.NUMBER)
        cursor.setinputsizes(carga=oracledb.NUMBER)
        cursor.execute("""
            INSERT INTO reclamo(id_persona,id_estacion,id_carga,tipo,descripcion)
            VALUES (:persona,:estacion,:carga,:tipo,:descripcion) RETURNING id_reclamo INTO :reclamo
        """, persona=person, estacion=body.id_estacion, carga=load_id,
            tipo=body.tipo, descripcion=body.descripcion, reclamo=claim)
        claim_id = int(claim.getvalue()[0])
        change(cursor, request, user, "INSERT", "RECLAMO", claim_id, updated={"estado": "ABIERTO", "tipo": body.tipo})
        db.commit()
        return {"id_reclamo": claim_id, "estado": "ABIERTO"}


@router.post("/reclamos/{id_reclamo}/estado")
def decide_claim(id_reclamo: int, body: ClaimDecision, request: Request, user: User):
    require_roles(user, "ADMIN_ESTACION")
    scope, params = station_scope(user, "r.id_estacion")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"SELECT r.estado FROM reclamo r WHERE r.id_reclamo=:id AND {scope} FOR UPDATE OF r.estado",
                       id=id_reclamo, **params)
        record = cursor.fetchone()
        if not record:
            raise HTTPException(404, "Reclamo no encontrado en su alcance.")
        old, = record
        if old not in {"ABIERTO", "EN_REVISION"} or old == body.estado:
            raise HTTPException(409, "El reclamo no admite esa transición.")
        cursor.execute("""
            UPDATE reclamo SET estado=:estado,respuesta=:respuesta,
                fecha_cierre=CASE WHEN :estado='EN_REVISION' THEN NULL ELSE CAST(SYSTIMESTAMP AS TIMESTAMP) END
             WHERE id_reclamo=:id
        """, estado=body.estado, respuesta=body.motivo, id=id_reclamo)
        change(cursor, request, user, "UPDATE", "RECLAMO", id_reclamo,
               previous={"estado": old}, updated={"estado": body.estado}, reason="RESPUESTA_RECLAMO")
        db.commit()
        return {"estado": body.estado}


@router.post("/alertas/{id_alerta}/estado")
def decide_alert(id_alerta: int, body: AlertDecision, request: Request, user: User):
    require_roles(user, "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL")
    scope, params = station_scope(user, "a.id_estacion")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"SELECT a.estado FROM alerta a WHERE a.id_alerta=:id AND {scope} FOR UPDATE OF a.estado",
                       id=id_alerta, **params)
        record = cursor.fetchone()
        if not record:
            raise HTTPException(404, "Alerta no encontrada en su alcance.")
        old, = record
        if old not in {"PENDIENTE", "EN_REVISION"} or old == body.estado:
            raise HTTPException(409, "La alerta no admite esa transición.")
        cursor.execute("""
            UPDATE alerta SET estado=:estado,
                fecha_resolucion=CASE WHEN :estado='EN_REVISION' THEN NULL ELSE CAST(SYSTIMESTAMP AS TIMESTAMP) END
            WHERE id_alerta=:id
        """, estado=body.estado, id=id_alerta)
        cursor.execute("""
            INSERT INTO historial_alerta(id_alerta,id_usuario,estado_anterior,estado_nuevo,observacion)
            VALUES (:alerta,:usuario,:anterior,:nuevo,:motivo)
        """, alerta=id_alerta, usuario=user["id_usuario"], anterior=old, nuevo=body.estado, motivo=body.motivo)
        change(cursor, request, user, "UPDATE", "ALERTA", id_alerta,
               previous={"estado": old}, updated={"estado": body.estado}, reason="DECISION_ALERTA")
        db.commit()
        return {"estado": body.estado}
