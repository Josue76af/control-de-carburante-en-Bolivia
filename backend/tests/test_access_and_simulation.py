from contextlib import contextmanager
import importlib

import oracledb
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("ORACLE_USER", "test")
    monkeypatch.setenv("ORACLE_PASSWORD", "test")
    monkeypatch.setenv("ORACLE_DSN", "localhost/test")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-only")
    monkeypatch.setattr(oracledb, "create_pool", lambda **kwargs: object())
    module = importlib.import_module("app.main")
    module.app.dependency_overrides.clear()
    yield module
    module.app.dependency_overrides.clear()


def test_proprietor_cannot_see_another_vehicle(api, monkeypatch):
    class Column:
        def __init__(self, name):
            self.name = name

    class Cursor:
        description = [Column("ID_PERSONA"), Column("PLACA")]

        def execute(self, statement, **params):
            assert params["placa"] == "OTRA123"

        def __iter__(self):
            return iter([(200, "OTRA123")])

    class Database:
        def cursor(self):
            return Cursor()

    @contextmanager
    def fake_connection():
        yield Database()

    monkeypatch.setattr(api, "connection", fake_connection)
    api.app.dependency_overrides[api.current_user] = lambda: {
        "roles": ["PROPIETARIO"], "id_persona": 100,
    }
    response = TestClient(api.app).get("/api/vehiculos/OTRA123")
    assert response.status_code == 404


def test_non_operator_cannot_simulate(api):
    api.app.dependency_overrides[api.current_user] = lambda: {
        "roles": ["AUDITOR"], "id_usuario": 1,
    }
    response = TestClient(api.app).post("/api/cargas/simular", json={
        "placa": "ABC123", "id_manguera": 1, "litros": 10,
        "biometria_simulada": True, "codigo_operacion": "PRUEBA-001",
    })
    assert response.status_code == 403


def test_simulation_rolls_back(api, monkeypatch):
    state = {"commits": 0, "rollbacks": 0}

    class Database:
        def commit(self):
            state["commits"] += 1

        def rollback(self):
            state["rollbacks"] += 1

    @contextmanager
    def fake_connection():
        database = Database()
        try:
            yield database
        finally:
            database.rollback()

    def fake_load(database, body, user):
        return {"monto_total_bs": 37, "detalles": [], "validaciones": ["Inventario"]}

    monkeypatch.setattr(api, "connection", fake_connection)
    monkeypatch.setattr(api, "execute_load", fake_load)
    api.app.dependency_overrides[api.current_user] = lambda: {
        "roles": ["OPERADOR"], "id_usuario": 1,
    }
    response = TestClient(api.app).post("/api/cargas/simular", json={
        "placa": "ABC123", "id_manguera": 1, "litros": 10,
        "biometria_simulada": True, "codigo_operacion": "PRUEBA-002",
    })
    assert response.status_code == 200
    assert response.json()["aprobada"] is True
    assert state == {"commits": 0, "rollbacks": 1}
