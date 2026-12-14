"""Pruebas de aceptación sobre un esquema aislado con cuentas creadas por seed_demo_accounts."""
import csv
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.settings import settings
from app.database.oracle import get_pool
from app.main import app


@pytest.fixture(scope="module")
def entorno():
    path = os.environ.get("SIGES_QA_CUENTAS")
    if not path:
        pytest.skip("Se requiere el CSV de cuentas del entorno de pruebas")
    if not settings.oracle_dsn.startswith("127.0.0.1:"):
        pytest.skip("Esta prueba está limitada al Oracle local")
    with Path(path).open(encoding="utf-8",newline="") as handle:
        accounts = {row["rol"]: row for row in csv.DictReader(handle)}
    yield accounts
    if get_pool.cache_info().currsize:
        get_pool().close(force=True)
    get_pool.cache_clear()


@pytest.mark.parametrize("role", ["PROPIETARIO","OPERADOR","ADMIN_ESTACION","SUPERVISOR","ADMIN_CENTRAL","AUDITOR"])
def test_panel_busqueda_reportes(role, entorno):
    account = entorno[role]
    period = {"desde":"2025-01-06","hasta":"2025-02-04","limite":2}
    with TestClient(app) as client:
        login_status = client.post("/api/v1/login",json={"usuario":account["usuario"],"clave":account["contrasena"]}).status_code
        assert login_status==200
        assert client.get("/api/v1/me").json()["roles"]==[role]
        result = client.get("/api/v1/resumen",params={"dias":30,"hasta":period["hasta"]})
        assert result.status_code==200, result.text
        assert result.json()["indicadores"]
        assert client.get("/api/v1/actividad",params=period).status_code==200
        found = client.get("/api/v1/buscar",params={"q":"BOL"})
        assert found.status_code==200 and len(found.json()["items"])<=15
        if role=="PROPIETARIO":
            own = {r["placa"] for r in client.get("/api/v1/propietario/vehiculos").json()}
            assert all(r["clave"] in own for r in found.json()["items"] if r["categoria"]=="Vehículos")
        for report in client.get("/api/v1/reportes").json():
            response=client.get("/api/v1/reportes/"+report["id"],params=period)
            assert response.status_code==200, (role,report["id"],response.text)
        if role not in ("ADMIN_CENTRAL","AUDITOR"):
            assert client.get("/api/v1/auditoria").status_code==403


def test_tarifas_bloqueos_y_cancelacion(entorno):
    account=entorno["OPERADOR"]
    with TestClient(app) as client:
        login_status = client.post("/api/v1/login",json={"usuario":account["usuario"],"clave":account["contrasena"]}).status_code
        assert login_status==200
        nozzles=client.get("/api/v1/mangueras").json()
        nozzle=next(n["id_manguera"] for n in nozzles if n["codigo"]=="M1")
        data={"placa":"0003BOL","ci":"00000003","rfid":"00000003","evidencia":"HUELLA_SIMULADA","id_manguera":nozzle,"litros":"35"}
        quote=client.post("/api/v1/pos/estimar",json=data)
        assert quote.status_code==200,quote.text
        assert {r["tarifa_aplicada"] for r in quote.json()["detalles"]}=={"SUBVENCIONADO","INTERNACIONAL"}
        assert client.post("/api/v1/pos/estimar",json={**data,"litros":1}).json()["detalles"][0]["tarifa_aplicada"]=="SUBVENCIONADO"
        assert client.post("/api/v1/pos/estimar",json={**data,"rfid":"00000004"}).status_code==404
        assert client.post("/api/v1/pos/estimar",json={**data,"evidencia":"NO_VERIFICADA"}).status_code==422
        diesel=next(n["id_manguera"] for n in nozzles if n["codigo"]=="M2")
        assert client.post("/api/v1/pos/estimar",json={**data,"id_manguera":diesel,"placa":"0008BOL","ci":"00000008","rfid":"00000008"}).status_code==422
        ineligible=client.post("/api/v1/pos/estimar",json={**data,"id_manguera":diesel,"placa":"1500BOL","ci":"00000001","rfid":"000005DC"})
        assert ineligible.status_code==200
        assert [d["tarifa_aplicada"] for d in ineligible.json()["detalles"]]==["INTERNACIONAL"]
        from uuid import uuid4
        code="QA-CANCEL-"+uuid4().hex
        authorization=client.post("/api/v1/pos/autorizar",json={**data,"codigo":code})
        assert authorization.status_code==201, authorization.text
        assert client.post("/api/v1/pos/"+code+"/cancelar").status_code==200


def test_integridad_utf8_y_restricciones(entorno):
    import oracledb
    with oracledb.connect(user="CARBURANTES",password=os.environ["SIGES_ORACLE_TEST_OWNER_PASSWORD"],dsn=settings.oracle_dsn) as db:
        cursor=db.cursor()
        cadena="áéíóúñü ÁÉÍÓÚÑÜ"
        cursor.execute("SELECT :cadena FROM dual",cadena=cadena)
        assert cursor.fetchone()[0]==cadena
        cursor.execute("SELECT nombres FROM persona WHERE semilla_num=2")
        assert cursor.fetchone()[0]=="Joaquín"
        cursor.execute("SELECT COUNT(*) FROM user_objects WHERE status='INVALID'")
        assert cursor.fetchone()[0]==0
        cursor.execute("SELECT COUNT(*) FROM vehiculo WHERE semilla_num IS NOT NULL AND cilindrada_cc IS NULL")
        assert cursor.fetchone()[0]==0
        for sql in ("UPDATE persona SET ci='1234567X' WHERE semilla_num=1",
                    "UPDATE vehiculo SET placa='0002BOL' WHERE semilla_num=1",
                    "UPDATE vehiculo SET rfid='0000000Z' WHERE semilla_num=1"):
            with pytest.raises(oracledb.IntegrityError):
                cursor.execute(sql)
        db.rollback()


def test_inventario_alerta_y_reclamo(entorno):
    if os.environ.get("SIGES_ORACLE_TEST_WRITES") != "1":
        pytest.skip("Requiere la copia Oracle habilitada para pruebas de escritura")

    def iniciar(client, role):
        account = entorno[role]
        status = client.post("/api/v1/login", json={
            "usuario": account["usuario"], "clave": account["contrasena"]
        }).status_code
        assert status == 200

    with TestClient(app) as admin, TestClient(app) as owner:
        iniciar(admin, "ADMIN_ESTACION")
        iniciar(owner, "PROPIETARIO")
        station = admin.get("/api/v1/estaciones").json()["items"][0]["id_estacion"]
        claim = owner.post("/api/v1/reclamos", json={
            "id_estacion": station, "tipo": "ATENCION", "descripcion": "Prueba local de atención en estación."
        })
        assert claim.status_code == 201, claim.text
        claim_url = f"/api/v1/reclamos/{claim.json()['id_reclamo']}/estado"
        decision = {"estado": "RESUELTO", "motivo": "Verificación local del procedimiento."}
        assert owner.post(claim_url, json=decision).status_code == 403
        assert admin.post(claim_url, json=decision).json()["estado"] == "RESUELTO"

        tank = admin.get("/api/v1/inventario").json()["items"][0]
        tank_id = tank["id_tanque"]
        measured = 0 if tank["saldo_estimado_l"] > 100 else tank["capacidad_max_l"]
        result = admin.post("/api/v1/inventario/mediciones", json={
            "id_tanque": tank_id, "saldo_fisico_l": measured, "observaciones": "Medición de prueba local"
        })
        assert result.status_code == 201, result.text
        assert result.json()["alerta"]
        history = admin.get(f"/api/v1/inventario/{tank_id}/historial")
        assert history.status_code == 200, history.text
        events = history.json()["items"]
        assert any(e["tipo"] == "MEDICION" and e["referencia"] == result.json()["id_medicion"] for e in events)
        alert = next(e for e in events if e["tipo"] == "ALERTA · DIFERENCIA_INVENTARIO")
        state = admin.post(f"/api/v1/alertas/{alert['referencia']}/estado", json={
            "estado": "RESUELTA", "motivo": "Cierre de prueba local."
        })
        assert state.status_code == 200, state.text
