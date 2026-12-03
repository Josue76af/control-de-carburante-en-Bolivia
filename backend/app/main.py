from contextlib import contextmanager
from decimal import Decimal
import re
import time

import oracledb
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from pwdlib import PasswordHash


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    oracle_user: str
    oracle_password: str
    oracle_dsn: str
    session_secret: str
    allowed_origin: str = "http://localhost:5173"
    secure_cookies: bool = False


settings = Settings()
password_hash = PasswordHash.recommended()
signer = URLSafeTimedSerializer(settings.session_secret, salt="carburantes-session")
pool = oracledb.create_pool(
    user=settings.oracle_user,
    password=settings.oracle_password,
    dsn=settings.oracle_dsn,
    min=1,
    max=4,
    increment=1,
)
app = FastAPI(title="Control de carburantes")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.allowed_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
failed_logins: dict[str, tuple[int, float]] = {}


@contextmanager
def connection():
    with pool.acquire() as db:
        try:
            db.cursor().execute("ALTER SESSION SET CURRENT_SCHEMA = CARBURANTES")
            yield db
        finally:
            db.rollback()


def rows(cursor):
    names = [column.name.lower() for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor]


class LoginRequest(BaseModel):
    usuario: str = Field(min_length=1, max_length=60)
    clave: str = Field(min_length=1, max_length=256)


class LoadRequest(BaseModel):
    placa: str = Field(min_length=1, max_length=15)
    id_manguera: int = Field(gt=0)
    litros: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    biometria_simulada: bool
    codigo_operacion: str = Field(min_length=8, max_length=80)


def current_user(session: str | None = Cookie(default=None)):
    if not session:
        raise HTTPException(401, "Inicie sesión")
    try:
        user_id = signer.loads(session, max_age=8 * 3600)
    except (BadSignature, SignatureExpired):
        raise HTTPException(401, "Sesión vencida") from None
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT u.id_usuario, u.usuario, u.nombre_completo, u.estado,
                      v.id_persona
                 FROM usuario_sistema u
                 LEFT JOIN web_usuario_persona v ON v.id_usuario = u.id_usuario
                WHERE u.id_usuario = :user_id""",
            user_id=user_id,
        )
        user = rows(cursor)
        if not user or user[0]["estado"] != "ACTIVO":
            raise HTTPException(401, "Cuenta inactiva")
        cursor.execute(
            """SELECT r.nombre FROM rol r JOIN usuario_rol ur ON ur.id_rol = r.id_rol
                WHERE ur.id_usuario = :user_id""",
            user_id=user_id,
        )
        user[0]["roles"] = [row[0] for row in cursor]
        return user[0]


def operator(user=Depends(current_user)):
    if "OPERADOR" not in user["roles"]:
        raise HTTPException(403, "Se requiere el rol OPERADOR")
    return user


def require_roles(user, *roles):
    if not set(roles).intersection(user["roles"]):
        raise HTTPException(403, "Sin permiso para consultar esta sección")


@app.get("/api/health")
def health():
    with connection() as db:
        db.cursor().execute("SELECT 1 FROM dual")
    return {"estado": "ok"}


@app.get("/api/config")
def config():
    return {"mode": "oracle"}


@app.post("/api/login")
def login(body: LoginRequest, response: Response):
    username = body.usuario.strip().lower()
    attempts, blocked_until = failed_logins.get(username, (0, 0))
    if blocked_until > time.monotonic():
        raise HTTPException(429, "Demasiados intentos. Espere cinco minutos")
    if blocked_until:
        attempts = 0
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT id_usuario, hash_credencial FROM usuario_sistema
                WHERE lower(usuario) = :username AND estado = 'ACTIVO'""",
            username=username,
        )
        result = cursor.fetchone()
    valid = False
    if result and result[1].startswith("$argon2"):
        valid = password_hash.verify(body.clave, result[1])
    if not valid:
        attempts += 1
        failed_logins[username] = (attempts, time.monotonic() + 300 if attempts >= 5 else 0)
        raise HTTPException(401, "Credenciales inválidas")
    failed_logins.pop(username, None)
    response.set_cookie(
        "session", signer.dumps(int(result[0])), max_age=8 * 3600,
        httponly=True, secure=settings.secure_cookies, samesite="lax",
    )
    return {"estado": "autenticado"}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie("session")
    return {"estado": "sesión cerrada"}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


@app.get("/api/vehiculos/{placa}")
def vehicle(placa: str, user=Depends(current_user)):
    if len(placa) > 15:
        raise HTTPException(422, "Placa inválida")
    allowed = {"OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR"}
    if not allowed.intersection(user["roles"]) and "PROPIETARIO" not in user["roles"]:
        raise HTTPException(403, "Sin permiso")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT v.id_vehiculo, v.placa, v.estado, v.capacidad_tanque_l,
                      v.id_combustible, v.id_persona, p.nombres, p.apellidos, p.estado AS persona_estado
                 FROM vehiculo v JOIN persona p ON p.id_persona = v.id_persona
                WHERE upper(v.placa) = upper(:placa)""",
            placa=placa,
        )
        result = rows(cursor)
    if not result or ("PROPIETARIO" in user["roles"] and not allowed.intersection(user["roles"])
                      and result[0]["id_persona"] != user["id_persona"]):
        raise HTTPException(404, "Vehículo no encontrado")
    return result[0]


@app.get("/api/mangueras")
def nozzles(user=Depends(operator)):
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT m.id_manguera, m.codigo, e.nombre AS estacion, e.id_estacion,
                      t.saldo_estimado_l, t.id_combustible
                 FROM manguera m JOIN surtidor s ON s.id_surtidor=m.id_surtidor
                 JOIN tanque_estacion t ON t.id_tanque=m.id_tanque
                 JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
                 JOIN asignacion_estacion a ON a.id_estacion=e.id_estacion
                WHERE a.id_usuario=:user_id
                  AND a.fecha_inicio<=TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))
                  AND (a.fecha_fin IS NULL OR a.fecha_fin>TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE)))
                ORDER BY e.nombre, m.codigo""",
            user_id=user["id_usuario"],
        )
        return rows(cursor)


@app.get("/api/propietario/vehiculos")
def owner_vehicles(user=Depends(current_user)):
    require_roles(user, "PROPIETARIO")
    if user["id_persona"] is None:
        raise HTTPException(403, "Cuenta sin propietario vinculado")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT v.id_vehiculo, v.placa, v.tipo_vehiculo, v.marca,
                      v.modelo, v.estado, v.capacidad_tanque_l, t.nombre AS combustible
                 FROM vehiculo v JOIN tipo_combustible t
                   ON t.id_combustible=v.id_combustible
                WHERE v.id_persona=:persona ORDER BY v.placa""",
            persona=user["id_persona"],
        )
        return rows(cursor)


@app.get("/api/propietario/cupo")
def owner_quota(user=Depends(current_user)):
    require_roles(user, "PROPIETARIO")
    if user["id_persona"] is None:
        raise HTTPException(403, "Cuenta sin propietario vinculado")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT c.litros_asignados, c.litros_consumidos,
                      c.litros_asignados-c.litros_consumidos AS litros_disponibles,
                      c.fecha_inicio_semana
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
            """SELECT litros_semanales FROM (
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
                "litros_disponibles": policy[0]}


@app.get("/api/propietario/historial")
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


@app.get("/api/estaciones")
def stations(user=Depends(current_user)):
    require_roles(user, "OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT id_estacion, codigo, nombre, departamento, municipio,
                      estado, latitud, longitud
                 FROM estacion_servicio ORDER BY nombre"""
        )
        return rows(cursor)


@app.get("/api/inventario")
def inventory(user=Depends(current_user)):
    require_roles(user, "ADMIN_ESTACION", "ADMIN_CENTRAL", "AUDITOR")
    with connection() as db:
        cursor = db.cursor()
        if "ADMIN_ESTACION" in user["roles"] and "ADMIN_CENTRAL" not in user["roles"] and "AUDITOR" not in user["roles"]:
            cursor.execute(
                """SELECT t.id_tanque, e.nombre AS estacion, t.codigo,
                          f.nombre AS combustible, t.saldo_estimado_l,
                          t.capacidad_max_l, t.estado
                     FROM tanque_estacion t
                     JOIN estacion_servicio e ON e.id_estacion=t.id_estacion
                     JOIN tipo_combustible f ON f.id_combustible=t.id_combustible
                    WHERE EXISTS (
                      SELECT 1 FROM asignacion_estacion a
                       WHERE a.id_usuario=:user_id AND a.id_estacion=t.id_estacion
                         AND a.fecha_inicio<=TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))
                         AND (a.fecha_fin IS NULL OR a.fecha_fin>TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))))
                    ORDER BY e.nombre, t.codigo""",
                user_id=user["id_usuario"],
            )
        else:
            cursor.execute(
                """SELECT t.id_tanque, e.nombre AS estacion, t.codigo,
                          f.nombre AS combustible, t.saldo_estimado_l,
                          t.capacidad_max_l, t.estado
                     FROM tanque_estacion t
                     JOIN estacion_servicio e ON e.id_estacion=t.id_estacion
                     JOIN tipo_combustible f ON f.id_combustible=t.id_combustible
                    ORDER BY e.nombre, t.codigo"""
            )
        return rows(cursor)


@app.get("/api/alertas")
def alerts(user=Depends(current_user)):
    require_roles(user, "PROPIETARIO", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR")
    with connection() as db:
        cursor = db.cursor()
        if "PROPIETARIO" in user["roles"] and not set(user["roles"]).intersection({"SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR"}):
            cursor.execute(
                """SELECT * FROM (SELECT id_alerta, tipo, severidad,
                          descripcion, estado, fecha_deteccion
                     FROM alerta WHERE id_persona=:persona
                       OR id_vehiculo IN (SELECT id_vehiculo FROM vehiculo WHERE id_persona=:persona)
                    ORDER BY fecha_deteccion DESC) WHERE ROWNUM<=100""",
                persona=user["id_persona"],
            )
        else:
            cursor.execute(
                """SELECT * FROM (SELECT id_alerta, tipo, severidad,
                          descripcion, estado, fecha_deteccion
                     FROM alerta ORDER BY fecha_deteccion DESC) WHERE ROWNUM<=100"""
            )
        return rows(cursor)


@app.get("/api/auditoria")
def audit(user=Depends(current_user)):
    require_roles(user, "AUDITOR", "ADMIN_CENTRAL")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(
            """SELECT * FROM (SELECT id_auditoria, id_usuario, accion, objeto,
                      id_registro, fecha_hora
                 FROM auditoria_funcional ORDER BY fecha_hora DESC)
                WHERE ROWNUM<=100"""
        )
        return rows(cursor)


def execute_load(db, body: LoadRequest, user):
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
        "SELECT id_vehiculo, id_persona FROM vehiculo WHERE upper(placa)=upper(:placa)",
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


@app.post("/api/cargas/simular")
def simulate(body: LoadRequest, user=Depends(operator)):
    with connection() as db:
        result = execute_load(db, body, user)
        return {"aprobada": True, "monto_total_bs": result["monto_total_bs"],
                "detalles": result["detalles"], "validaciones": result["validaciones"]}


@app.post("/api/cargas/confirmar")
def confirm(body: LoadRequest, user=Depends(operator)):
    with connection() as db:
        cursor = db.cursor()
        cursor.execute("SELECT COUNT(*) FROM web_schema_version WHERE version_num=3")
        if cursor.fetchone()[0] != 1:
            raise HTTPException(503, "Confirmación pendiente de controles de anomalías y pruebas en Oracle")
        result = execute_load(db, body, user)
        cursor.execute(
            """INSERT INTO auditoria_funcional
               (id_usuario, usuario_bd, accion, objeto, id_registro, valor_despues)
               VALUES (:user_id, USER, 'INSERT', 'CARGA_COMBUSTIBLE', :load_id, :detail)""",
            user_id=user["id_usuario"], load_id=str(result["id_carga"]),
            detail=f"Placa {body.placa.upper()}, {body.litros} litros",
        )
        db.commit()
        return {"confirmada": True, **result}
