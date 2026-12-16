from decimal import Decimal
import logging
import re

import oracledb
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core.access import require_roles, station_scope
from app.core.settings import settings
from app.database.oracle import connection, rows
from app.modules import administracion, auth, consultas, gestion, operaciones, reportes, reservas
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler

app = FastAPI(title="SIGES-BO", version="1.0", docs_url="/api/docs",
              openapi_url="/api/openapi.json", redoc_url=None)
router = APIRouter()
current_user = auth.current_user
logger = logging.getLogger(__name__)
app.add_middleware(
    CORSMiddleware, allow_origins=[settings.allowed_origin],
    allow_credentials=True, allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if "/administracion/gestion/" in request.url.path:
        return JSONResponse({"detail": "Revise los campos, el rol y la longitud de la contraseña."}, status_code=422)
    return await request_validation_exception_handler(request, exc)


@app.middleware("http")
async def origin_and_cache(request: Request, next_handler):
    if request.url.path.startswith("/api/") and request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if (origin is not None and origin.rstrip("/") != settings.allowed_origin.rstrip("/")
                or request.headers.get("sec-fetch-site") == "cross-site"):
            return JSONResponse({"detail": "Origen de solicitud no permitido"}, status_code=403)
    response = await next_handler(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(oracledb.Error)
async def database_unavailable(request: Request, error: oracledb.Error):
    code = getattr(error.args[0], "full_code", "ORACLE")
    logger.error("Fallo de base de datos %s en %s %s", code, request.method, request.url.path)
    return JSONResponse({"detail": "Servicio Oracle no disponible"}, status_code=503)


def operator(user=Depends(current_user)):
    require_roles(user, "OPERADOR")
    return user


@router.get("/health")
def health():
    with connection() as db:
        db.cursor().execute("SELECT 1 FROM dual")
    return {"estado": "ok"}


@router.get("/config")
def config():
    return {"mode": "oracle", "biometria_simulada": settings.oracle_simulation_enabled}


@router.get("/me")
def me(user=Depends(current_user)):
    return user


class LoadRequest(BaseModel):
    placa: str = Field(min_length=1, max_length=15)
    id_manguera: int = Field(gt=0)
    litros: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    biometria_simulada: bool
    codigo_operacion: str = Field(min_length=8, max_length=80)


@router.get("/vehiculos/{placa}")
def vehicle(placa: str, user=Depends(current_user)):
    if len(placa) > 15:
        raise HTTPException(422, "Placa inválida")
    allowed = {"OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR"}
    if not allowed.intersection(user["roles"]) and "PROPIETARIO" not in user["roles"]:
        raise HTTPException(403, "Sin permiso")
    role = user["roles"][0]
    scope, params = "1=1", {}
    if role == "OPERADOR":
        assigned, params = station_scope(user, "e.id_estacion")
        scope = f"EXISTS (SELECT 1 FROM estacion_servicio e WHERE e.estado='ACTIVA' AND {assigned})"
    elif role in {"ADMIN_ESTACION", "SUPERVISOR", "AUDITOR"}:
        assigned, params = station_scope(user, "s.id_estacion")
        scope = f"EXISTS (SELECT 1 FROM solicitud_carga s WHERE s.id_vehiculo=v.id_vehiculo AND {assigned})"
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            f"""SELECT v.id_vehiculo, v.placa, v.estado, v.capacidad_tanque_l,
                      v.marca,v.modelo,v.cilindrada_cc,v.id_combustible, v.id_persona, p.nombres, p.apellidos, p.estado AS persona_estado
                 FROM vehiculo v JOIN persona p ON p.id_persona = v.id_persona
                WHERE upper(v.placa) = upper(:placa) AND {scope}""",
            placa=placa, **params,
        )
        result = rows(cursor)
    if not result or ("PROPIETARIO" in user["roles"] and not allowed.intersection(user["roles"])
                      and result[0]["id_persona"] != user["id_persona"]):
        raise HTTPException(404, "Vehículo no encontrado")
    return result[0]


@router.get("/mangueras")
def nozzles(user=Depends(operator)):
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT DISTINCT m.id_manguera, m.codigo, e.nombre AS estacion, e.id_estacion,
                      t.saldo_estimado_l, t.id_combustible
                 FROM manguera m JOIN surtidor s ON s.id_surtidor=m.id_surtidor
                 JOIN tanque_estacion t ON t.id_tanque=m.id_tanque
                 JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
                 JOIN asignacion_estacion a ON a.id_estacion=e.id_estacion
                WHERE a.id_usuario=:user_id
                  AND e.estado='ACTIVA' AND s.estado='ACTIVO'
                  AND t.estado='ACTIVO' AND m.estado='ACTIVA'
                  AND t.id_estacion=e.id_estacion
                  AND a.fecha_inicio<=TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))
                  AND (a.fecha_fin IS NULL OR a.fecha_fin>TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE)))
                ORDER BY e.nombre, m.codigo""",
            user_id=user["id_usuario"],
        )
        return rows(cursor)


@router.get("/propietario/vehiculos")
def owner_vehicles(user=Depends(current_user)):
    require_roles(user, "PROPIETARIO")
    if user["id_persona"] is None:
        raise HTTPException(403, "Cuenta sin propietario vinculado")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT v.id_vehiculo, v.placa, v.tipo_vehiculo, v.marca,
                      v.modelo, v.estado, v.capacidad_tanque_l, v.cilindrada_cc, t.nombre AS combustible,
                      CASE WHEN EXISTS (SELECT 1 FROM habilitacion_vehiculo h
                          WHERE h.id_persona=v.id_persona AND h.id_vehiculo=v.id_vehiculo
                            AND h.habilitado_desde<=CAST(SYSTIMESTAMP AS TIMESTAMP)
                            AND (h.habilitado_hasta IS NULL OR h.habilitado_hasta>CAST(SYSTIMESTAMP AS TIMESTAMP)))
                        THEN 'VIGENTE' ELSE 'SIN HABILITACIÓN' END AS subvencion
                 FROM vehiculo v JOIN tipo_combustible t
                   ON t.id_combustible=v.id_combustible
                WHERE v.id_persona=:persona ORDER BY v.placa""",
            persona=user["id_persona"],
        )
        return rows(cursor)


@router.get("/propietario/cupo")
def owner_quota(user=Depends(current_user)):
    require_roles(user, "PROPIETARIO")
    if user["id_persona"] is None:
        raise HTTPException(403, "Cuenta sin propietario vinculado")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT c.litros_asignados, c.litros_consumidos,
                      c.litros_asignados-c.litros_consumidos AS litros_disponibles,
                      c.fecha_inicio_semana, TO_CHAR(c.fecha_inicio_semana+7,'DD/MM/YYYY') AS renovacion
                 FROM cupo_semanal c
                WHERE c.id_persona=:persona
                  AND c.fecha_inicio_semana=TRUNC(
                    CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE),'IW')""",
            persona=user["id_persona"],
        )
        quota = rows(cursor)
        if quota:
            return quota[0]
        cursor.execute(
            """SELECT litros_semanales,TO_CHAR(TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE),'IW')+7,'DD/MM/YYYY') FROM (
                 SELECT litros_semanales FROM politica_subvencion
                  WHERE vigencia_desde<=TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))
                    AND (vigencia_hasta IS NULL OR vigencia_hasta>TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE)))
                  ORDER BY vigencia_desde DESC, id_politica DESC
               ) WHERE ROWNUM=1"""
        )
        policy = cursor.fetchone()
        if not policy:
            raise HTTPException(503, "No hay política vigente")
        return {"litros_asignados": policy[0], "litros_consumidos": 0,
                "litros_disponibles": policy[0], "renovacion":policy[1]}


@router.get("/propietario/historial")
def owner_history(user=Depends(current_user)):
    require_roles(user, "PROPIETARIO")
    if user["id_persona"] is None:
        raise HTTPException(403, "Cuenta sin propietario vinculado")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT * FROM (
                 SELECT c.id_carga, s.codigo_operacion, v.placa,
                        e.nombre AS estacion, c.litros_reales,
                        c.monto_total_bs, c.fecha_fin
                   FROM carga_combustible c
                   JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud
                   JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo
                   JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
                  WHERE s.id_persona=:persona
                  ORDER BY c.fecha_fin DESC
               ) WHERE ROWNUM<=100""",
            persona=user["id_persona"],
        )
        return rows(cursor)


def execute_load(db, body: LoadRequest, user):
    if not settings.oracle_simulation_enabled:
        raise HTTPException(503, "El adaptador biométrico de demostración está deshabilitado")
    version = db.cursor()
    version.execute("SELECT COUNT(*) FROM web_schema_version WHERE version_num=2")
    if version.fetchone()[0] != 1:
        raise HTTPException(503, "Instale la migración 002 antes de procesar cargas")
    if not body.biometria_simulada:
        raise HTTPException(422, "Validación biométrica simulada rechazada")
    if len(body.codigo_operacion.strip()) < 8:
        raise HTTPException(422, "Código de operación inválido")
    cursor = db.cursor()
    cursor.execute(
        """SELECT v.id_vehiculo, v.id_persona FROM vehiculo v JOIN persona p ON p.id_persona=v.id_persona
           WHERE upper(v.placa)=upper(:placa) AND v.semilla_num IS NOT NULL AND p.semilla_num IS NOT NULL
             AND EXISTS (SELECT 1 FROM manguera m JOIN tanque_estacion t ON t.id_tanque=m.id_tanque
             JOIN estacion_servicio e ON e.id_estacion=t.id_estacion WHERE m.id_manguera=:manguera AND e.semilla_num IS NOT NULL)""",
        manguera=body.id_manguera,
        placa=body.placa,
    )
    vehicle_row = cursor.fetchone()
    if not vehicle_row:
        raise HTTPException(404, "Vehículo no encontrado")
    request_id = cursor.var(oracledb.NUMBER)
    load_id = cursor.var(oracledb.NUMBER)
    try:
        cursor.callproc("PRC_M3_REGISTRAR_CARGA", [
            vehicle_row[1], vehicle_row[0], body.id_manguera,
            user["id_usuario"], body.litros, body.codigo_operacion.strip(),
            request_id, load_id,
        ])
    except oracledb.DatabaseError as error:
        match = re.search(r"ORA-20\d{3}: ([^\n]+)", str(error))
        message = match.group(1) if match else "La carga fue rechazada por Oracle"
        raise HTTPException(422, message) from None
    cursor.execute(
        """SELECT c.monto_total_bs, s.id_estacion FROM carga_combustible c
           JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud
           WHERE c.id_carga=:load_id""",
        load_id=load_id.getvalue(),
    )
    amount, station_id = cursor.fetchone()
    cursor.execute(
        """SELECT tarifa_aplicada, litros, precio_unitario_bs, subtotal_bs
           FROM detalle_carga WHERE id_carga=:load_id ORDER BY id_detalle""",
        load_id=load_id.getvalue(),
    )
    details = rows(cursor)
    return {"id_solicitud": int(request_id.getvalue()), "id_carga": int(load_id.getvalue()),
            "id_estacion": int(station_id), "monto_total_bs": amount,
            "detalles": details, "validaciones": ["Vehículo", "Habilitación", "Bloqueos",
            "Operador", "Inventario", "Cupo y tarifas"]}


@router.post("/cargas/simular")
def simulate(body: LoadRequest, user=Depends(operator)):
    with connection() as db:
        result = execute_load(db, body, user)
        return {"aprobada": True, "monto_total_bs": result["monto_total_bs"],
                "detalles": result["detalles"], "validaciones": result["validaciones"]}


@router.post("/cargas/confirmar")
def confirm(user=Depends(operator)):
    raise HTTPException(503, "Confirmación pendiente de identificación y reserva transaccional")


from app.modules import busqueda

router.include_router(busqueda.router)
router.include_router(auth.router)
router.include_router(consultas.router)
router.include_router(operaciones.router)
router.include_router(reservas.router)
router.include_router(reportes.router)
router.include_router(administracion.router)
router.include_router(gestion.router)
app.include_router(router, prefix="/api/v1")
app.include_router(router, prefix="/api", include_in_schema=False)
