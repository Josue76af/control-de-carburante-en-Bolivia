"""Vista local con datos sintéticos. No abre conexiones Oracle."""

from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt
from threading import RLock
from zoneinfo import ZoneInfo
import secrets

from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, Field


ZONE = ZoneInfo("America/La_Paz")
ROLES = ("PROPIETARIO", "OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR")
PRICES = {1: Decimal("3.70"), 2: Decimal("3.50")}
INTERNATIONAL = {1: Decimal("8.00"), 2: Decimal("8.50")}
signer = URLSafeTimedSerializer(secrets.token_urlsafe(32), salt="local-demo")
app = FastAPI(title="Carburantes · vista local")


class RoleRequest(BaseModel):
    role: str


class LoadRequest(BaseModel):
    placa: str = Field(min_length=1, max_length=15)
    id_manguera: int = Field(gt=0)
    litros: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    biometria_simulada: bool
    codigo_operacion: str = Field(min_length=8, max_length=80)


class DemoStore:
    def __init__(self):
        self.lock = RLock()
        self.people = {number: {"id_persona": number, "nombres": f"Persona {number:04d}",
                                "apellidos": "Sintética", "estado": "ACTIVO"}
                       for number in range(1, 1001)}
        self.vehicles = {}
        self.vehicles_by_owner = defaultdict(list)
        for number in range(1, 1501):
            owner = (number - 1) % 1000 + 1
            vehicle = {"id_vehiculo": number, "id_persona": owner,
                       "placa": f"SIM-{number:04d}", "tipo_vehiculo": "AUTO" if number <= 1000 else "MOTO",
                       "marca": "Demo", "modelo": f"Modelo {number % 10}",
                       "id_combustible": 1 if number % 2 else 2,
                       "capacidad_tanque_l": 45 if number <= 1000 else 20,
                       "estado": "ACTIVO"}
            self.vehicles[vehicle["placa"]] = vehicle
            self.vehicles_by_owner[owner].append(vehicle)
        self.vehicles["SIM-0009"]["estado"] = "INACTIVO"
        self.stations = {}
        self.nozzles = {}
        for number in range(1, 21):
            latitude = round(-17.40 + number * 0.002, 7)
            longitude = round(-66.16 + number * 0.002, 7)
            if number == 20:
                latitude, longitude = -16.5, -68.15
            station = {"id_estacion": number, "codigo": f"SIM-ES-{number:02d}",
                       "nombre": f"Estación sintética {number:02d}",
                       "departamento": "La Paz" if number == 20 else "Cochabamba",
                       "municipio": "La Paz" if number == 20 else "Cochabamba",
                       "latitud": latitude, "longitud": longitude, "estado": "ACTIVA"}
            self.stations[number] = station
            for fuel in (1, 2):
                nozzle_id = (number - 1) * 2 + fuel
                self.nozzles[nozzle_id] = {"id_manguera": nozzle_id, "codigo": f"M{fuel}",
                                           "estacion": station["nombre"], "id_estacion": number,
                                           "id_combustible": fuel,
                                           "saldo_estimado_l": Decimal("6000.00"),
                                           "capacidad_max_l": Decimal("12000.00"),
                                           "estado": "ACTIVA"}
        self.history = []
        self.by_owner = defaultdict(list)
        self.by_vehicle = defaultdict(list)
        self.quota = defaultdict(lambda: Decimal("0"))
        self.alerts = []
        self.audit = []
        self.codes = {}
        now = datetime.now(ZONE)
        start = now - timedelta(days=180)
        for number in range(1, 50001):
            owner = (number - 1) % 1000 + 1
            vehicles = self.vehicles_by_owner[owner]
            vehicle = vehicles[(number // 1000) % len(vehicles)]
            station_id = (number - 1) % 20 + 1
            fuel = vehicle["id_combustible"]
            nozzle = self.nozzles[(station_id - 1) * 2 + fuel]
            at = start + timedelta(seconds=(number - 1) * 180 * 86400 / 50000)
            liters = Decimal("1.00")
            record = {"id_carga": number, "codigo_operacion": f"SIM-HIST-{number:06d}",
                      "id_persona": owner, "id_vehiculo": vehicle["id_vehiculo"],
                      "placa": vehicle["placa"], "id_estacion": station_id,
                      "estacion": self.stations[station_id]["nombre"],
                      "litros_reales": liters, "monto_total_bs": PRICES[fuel],
                      "fecha_fin": at.isoformat()}
            self.history.append(record)
            self.by_owner[owner].append(record)
            self.by_vehicle[vehicle["placa"]].append(record)
            nozzle["saldo_estimado_l"] -= liters
            if at.date() >= (now.date() - timedelta(days=now.weekday())):
                self.quota[owner] += liters
        monday = now.date() - timedelta(days=now.weekday())
        for index, record in enumerate(self.by_owner[10][-30:]):
            record["fecha_fin"] = (
                datetime.combine(monday, time(8, 0), ZONE)
                + timedelta(minutes=index * 10)
            ).isoformat()
        self.quota[10] = Decimal("30.00")
        self.nozzles[5]["saldo_estimado_l"] = Decimal("2.00")
        for index, record in enumerate(self.history[-20:], start=1):
            self.audit.append({"id_auditoria": index, "id_usuario": 2,
                               "accion": "INSERT", "objeto": "CARGA_COMBUSTIBLE",
                               "id_registro": str(record["id_carga"]),
                               "fecha_hora": record["fecha_fin"]})
        self.alerts.append({"id_alerta": 1, "id_persona": 8, "id_vehiculo": 8,
                            "tipo": "BLOQUEO", "severidad": "ALTA",
                            "descripcion": "Escenario sintético de persona bloqueada",
                            "estado": "PENDIENTE", "fecha_deteccion": now.isoformat()})
        self.last_special = now - timedelta(minutes=5)
        last_record = self.by_vehicle["SIM-0007"][-1]
        if datetime.fromisoformat(last_record["fecha_fin"]).date() < monday:
            self.quota[7] += Decimal("1.00")
        original_nozzle = (last_record["id_estacion"] - 1) * 2 + 1
        self.nozzles[original_nozzle]["saldo_estimado_l"] += Decimal("1.00")
        self.nozzles[39]["saldo_estimado_l"] -= Decimal("1.00")
        last_record["id_estacion"] = 20
        last_record["estacion"] = self.stations[20]["nombre"]
        last_record["fecha_fin"] = self.last_special.isoformat()


store = DemoStore()


def current_user(session: str | None = Cookie(default=None)):
    if not session:
        raise HTTPException(401, "Seleccione un perfil de demostración")
    try:
        role = signer.loads(session, max_age=8 * 3600)
    except BadSignature:
        raise HTTPException(401, "Sesión de demostración vencida") from None
    if role not in ROLES:
        raise HTTPException(401, "Perfil inválido")
    return {"id_usuario": ROLES.index(role) + 1, "usuario": f"demo_{role.lower()}",
            "nombre_completo": f"Demostración {role.replace('_', ' ').title()}",
            "roles": [role], "id_persona": 1 if role == "PROPIETARIO" else None}


def require_role(user, *roles):
    if not set(roles).intersection(user["roles"]):
        raise HTTPException(403, "Sin permiso para este perfil")


@app.get("/api/config")
def config():
    return {"mode": "demo", "counts": {"propietarios": 1000, "vehiculos": 1500,
                                      "estaciones": 20, "operaciones": len(store.history)}}


@app.get("/api/health")
def health():
    return {"estado": "ok", "modo": "demo"}


@app.post("/api/demo/role")
def select_role(body: RoleRequest, response: Response):
    if body.role not in ROLES:
        raise HTTPException(422, "Perfil desconocido")
    response.set_cookie("session", signer.dumps(body.role), max_age=8 * 3600,
                        httponly=True, samesite="lax")
    return {"estado": "perfil seleccionado"}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie("session")
    return {"estado": "sesión cerrada"}


@app.get("/api/demo/examples")
def examples(user=Depends(current_user)):
    return [
        {"placa": "SIM-0001", "escenario": "Carga válida"},
        {"placa": "SIM-0007", "escenario": "Viaje imposible desde La Paz"},
        {"placa": "SIM-0008", "escenario": "Persona bloqueada"},
        {"placa": "SIM-0009", "escenario": "Vehículo inactivo"},
        {"placa": "SIM-0010", "escenario": "Cupo subvencionado agotado"},
    ]


@app.get("/api/vehiculos/{placa}")
def vehicle(placa: str, user=Depends(current_user)):
    item = store.vehicles.get(placa.upper())
    if not item or ("PROPIETARIO" in user["roles"] and item["id_persona"] != user["id_persona"]):
        raise HTTPException(404, "Vehículo no encontrado")
    person = store.people[item["id_persona"]]
    return {**item, "nombres": person["nombres"], "apellidos": person["apellidos"],
            "persona_estado": person["estado"]}


@app.get("/api/mangueras")
def nozzles(user=Depends(current_user)):
    require_role(user, "OPERADOR")
    return list(store.nozzles.values())


def distance_km(first, second):
    lat1, lon1 = radians(first["latitud"]), radians(first["longitud"])
    lat2, lon2 = radians(second["latitud"]), radians(second["longitud"])
    step = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(step))


def evaluate(body: LoadRequest, user):
    require_role(user, "OPERADOR")
    if not body.biometria_simulada:
        raise HTTPException(422, "Validación biométrica simulada rechazada")
    vehicle = store.vehicles.get(body.placa.upper())
    nozzle = store.nozzles.get(body.id_manguera)
    if not vehicle:
        raise HTTPException(404, "Vehículo no encontrado")
    if not nozzle:
        raise HTTPException(422, "Manguera inexistente")
    person = store.people[vehicle["id_persona"]]
    if person["estado"] != "ACTIVO" or vehicle["id_persona"] == 8:
        raise HTTPException(422, "Persona con bloqueo vigente")
    if vehicle["estado"] != "ACTIVO":
        raise HTTPException(422, "Vehículo inactivo o bloqueado")
    if body.litros > vehicle["capacidad_tanque_l"]:
        raise HTTPException(422, "Litros mayores a la capacidad nominal")
    if vehicle["id_combustible"] != nozzle["id_combustible"]:
        raise HTTPException(422, "Combustible incompatible con el vehículo")
    if nozzle["estado"] != "ACTIVA":
        raise HTTPException(422, "Manguera inactiva")
    if body.litros > nozzle["saldo_estimado_l"]:
        raise HTTPException(422, "Inventario insuficiente")
    if vehicle["placa"] == "SIM-0007" and nozzle["id_estacion"] != 20:
        hours = (datetime.now(ZONE) - store.last_special).total_seconds() / 3600
        kilometers = distance_km(store.stations[20], store.stations[nozzle["id_estacion"]])
        if kilometers > 180 * hours:
            raise HTTPException(422, "Viaje geográficamente imposible")
    remaining = max(Decimal("0"), Decimal("30") - store.quota[vehicle["id_persona"]])
    subsidized = min(body.litros, remaining)
    international = body.litros - subsidized
    details = []
    for label, amount, price in (("SUBVENCIONADO", subsidized, PRICES[vehicle["id_combustible"]]),
                                 ("INTERNACIONAL", international, INTERNATIONAL[vehicle["id_combustible"]])):
        if amount:
            details.append({"tarifa_aplicada": label, "litros": amount,
                            "precio_unitario_bs": price, "subtotal_bs": amount * price})
    return {"monto_total_bs": sum((entry["subtotal_bs"] for entry in details), Decimal("0")),
            "detalles": details, "validaciones": ["Vehículo", "Habilitación", "Bloqueos",
            "Operador", "Inventario", "Cupo y tarifas"], "subsidized": subsidized,
            "vehicle": vehicle, "nozzle": nozzle}


def public_result(result):
    return {key: result[key] for key in ("monto_total_bs", "detalles", "validaciones")}


@app.post("/api/cargas/simular")
def simulate(body: LoadRequest, user=Depends(current_user)):
    with store.lock:
        return {"aprobada": True, **public_result(evaluate(body, user))}


@app.post("/api/cargas/confirmar")
def confirm(body: LoadRequest, user=Depends(current_user)):
    with store.lock:
        request_key = (body.placa.upper(), body.id_manguera, body.litros,
                       body.biometria_simulada)
        existing = store.codes.get(body.codigo_operacion)
        if existing:
            if existing["request"] != request_key:
                raise HTTPException(409, "Código de operación usado con otros datos")
            return {"confirmada": True, **existing["response"]}
        result = evaluate(body, user)
        vehicle, nozzle = result["vehicle"], result["nozzle"]
        now = datetime.now(ZONE)
        load_id = len(store.history) + 1
        record = {"id_carga": load_id, "codigo_operacion": body.codigo_operacion,
                  "id_persona": vehicle["id_persona"], "id_vehiculo": vehicle["id_vehiculo"],
                  "placa": vehicle["placa"], "id_estacion": nozzle["id_estacion"],
                  "estacion": nozzle["estacion"], "litros_reales": body.litros,
                  "monto_total_bs": result["monto_total_bs"], "fecha_fin": now.isoformat()}
        store.history.append(record)
        store.by_owner[vehicle["id_persona"]].append(record)
        store.by_vehicle[vehicle["placa"]].append(record)
        store.quota[vehicle["id_persona"]] += result["subsidized"]
        nozzle["saldo_estimado_l"] -= body.litros
        store.audit.append({"id_auditoria": len(store.audit) + 1,
                            "id_usuario": user["id_usuario"], "accion": "INSERT",
                            "objeto": "CARGA_COMBUSTIBLE", "id_registro": str(load_id),
                            "fecha_hora": now.isoformat()})
        response = {"id_carga": load_id, **public_result(result)}
        store.codes[body.codigo_operacion] = {"request": request_key, "response": response}
        return {"confirmada": True, **response}


@app.get("/api/propietario/vehiculos")
def owner_vehicles(user=Depends(current_user)):
    require_role(user, "PROPIETARIO")
    return [{**vehicle, "combustible": "Gasolina" if vehicle["id_combustible"] == 1 else "Diésel"}
            for vehicle in store.vehicles_by_owner[user["id_persona"]]]


@app.get("/api/propietario/cupo")
def owner_quota(user=Depends(current_user)):
    require_role(user, "PROPIETARIO")
    consumed = store.quota[user["id_persona"]]
    return {"litros_asignados": 30, "litros_consumidos": consumed,
            "litros_disponibles": max(Decimal("0"), Decimal("30") - consumed)}


@app.get("/api/propietario/historial")
def owner_history(user=Depends(current_user)):
    require_role(user, "PROPIETARIO")
    return list(reversed(store.by_owner[user["id_persona"]][-100:]))


@app.get("/api/estaciones")
def stations(user=Depends(current_user)):
    require_role(user, "OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR")
    return list(store.stations.values())


@app.get("/api/inventario")
def inventory(user=Depends(current_user)):
    require_role(user, "ADMIN_ESTACION", "ADMIN_CENTRAL", "AUDITOR")
    station_ids = {1} if "ADMIN_ESTACION" in user["roles"] else set(store.stations)
    return [{"id_tanque": item["id_manguera"], "estacion": item["estacion"],
             "codigo": item["codigo"], "combustible": "Gasolina" if item["id_combustible"] == 1 else "Diésel",
             "saldo_estimado_l": item["saldo_estimado_l"], "capacidad_max_l": item["capacidad_max_l"],
             "estado": item["estado"]}
            for item in store.nozzles.values() if item["id_estacion"] in station_ids]


@app.get("/api/alertas")
def alerts(user=Depends(current_user)):
    require_role(user, "PROPIETARIO", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR")
    if "PROPIETARIO" in user["roles"]:
        return [item for item in store.alerts if item["id_persona"] == user["id_persona"]]
    return store.alerts


@app.get("/api/auditoria")
def audit(user=Depends(current_user)):
    require_role(user, "AUDITOR", "ADMIN_CENTRAL")
    return list(reversed(store.audit[-100:]))
