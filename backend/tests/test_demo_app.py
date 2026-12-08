import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient

import demo_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(demo_app, "store", demo_app.DemoStore())
    with TestClient(demo_app.app) as test_client:
        yield test_client


def choose(client, role):
    response = client.post("/api/demo/role", json={"role": role})
    assert response.status_code == 200


def payload(code="SIM-TEST-001"):
    return {"placa": "SIM-0001", "id_manguera": 1, "litros": 10,
            "biometria_simulada": True, "codigo_operacion": code}


def test_seed_counts_and_owner_isolation(client):
    counts = client.get("/api/config").json()["counts"]
    assert counts == {"propietarios": 1000, "vehiculos": 1500,
                      "estaciones": 20, "operaciones": 50000}
    assert datetime.fromisoformat(demo_app.store.history[0]["fecha_fin"]) < (
        datetime.fromisoformat(demo_app.store.history[-1]["fecha_fin"]) - timedelta(days=179))
    for record in demo_app.store.history:
        assert record["id_persona"] == demo_app.store.vehicles[record["placa"]]["id_persona"]
    choose(client, "PROPIETARIO")
    assert client.get("/api/vehiculos/SIM-0001").status_code == 200
    assert client.get("/api/vehiculos/SIM-0002").status_code == 404
    assert client.get("/api/inventario").status_code == 403


def test_simulate_does_not_change_quota_or_inventory(client):
    choose(client, "OPERADOR")
    before = demo_app.store.nozzles[1]["saldo_estimado_l"]
    history_count = len(demo_app.store.history)
    response = client.post("/api/cargas/simular", json=payload())
    assert response.status_code == 200
    assert response.json()["aprobada"] is True
    assert demo_app.store.nozzles[1]["saldo_estimado_l"] == before
    assert len(demo_app.store.history) == history_count


def test_confirm_is_idempotent_and_updates_state(client):
    choose(client, "OPERADOR")
    before = demo_app.store.nozzles[1]["saldo_estimado_l"]
    first = client.post("/api/cargas/confirmar", json=payload("SIM-TEST-002"))
    second = client.post("/api/cargas/confirmar", json=payload("SIM-TEST-002"))
    changed = client.post("/api/cargas/confirmar", json={**payload("SIM-TEST-002"), "litros": 11})
    assert first.status_code == second.status_code == 200
    assert first.json()["id_carga"] == second.json()["id_carga"]
    assert changed.status_code == 409
    assert demo_app.store.nozzles[1]["saldo_estimado_l"] == before - 10
    assert len(demo_app.store.history) == 50001
    assert len(demo_app.store.audit) == 21


def test_invalid_scenarios(client):
    choose(client, "OPERADOR")
    blocked = client.post("/api/cargas/simular", json={**payload(), "placa": "SIM-0008"})
    inactive = client.post("/api/cargas/simular", json={**payload(), "placa": "SIM-0009"})
    incompatible = client.post("/api/cargas/simular", json={**payload(), "id_manguera": 2})
    impossible = client.post("/api/cargas/simular", json={**payload(), "placa": "SIM-0007"})
    assert blocked.status_code == 422
    assert inactive.status_code == 422
    assert incompatible.status_code == 422
    assert impossible.status_code == 200
    assert "Trayecto para revisión humana" in impossible.json()["validaciones"]
