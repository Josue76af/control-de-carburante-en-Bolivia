"""Integración explícita, exclusivamente contra el entorno Oracle sintético."""
from concurrent.futures import ThreadPoolExecutor
import os
from uuid import uuid4

import oracledb
import pytest
from fastapi.testclient import TestClient

from app.core.settings import settings
from app.database.oracle import get_pool
from app.main import app


@pytest.fixture
def oracle_demo(monkeypatch):
    prefix = "SIGES_ORACLE_TEST_"
    names = ("DSN", "OWNER_PASSWORD", "API_PASSWORD", "OPERATOR", "OPERATOR_PASSWORD")
    values = {name: os.environ.get(prefix + name) for name in names}
    if not all(values.values()):
        pytest.skip("Sin configuración Oracle de pruebas separada")
    owner = oracledb.connect(user="CARBURANTES", password=values["OWNER_PASSWORD"], dsn=values["DSN"])
    with owner:
        cursor = owner.cursor()
        cursor.execute("SELECT COUNT(*) FROM persona WHERE ci NOT LIKE 'DEMO-SIG-%'")
        assert cursor.fetchone() == (0,)
        cursor.execute("SELECT COUNT(*) FROM estacion_servicio WHERE codigo NOT LIKE 'DEMO-SIG-%'")
        assert cursor.fetchone() == (0,)
        monkeypatch.setattr(settings, "oracle_dsn", values["DSN"])
        monkeypatch.setattr(settings, "oracle_user", "CARBURANTES_API")
        monkeypatch.setattr(settings, "oracle_password", values["API_PASSWORD"])
        monkeypatch.setattr(settings, "oracle_simulation_enabled", True)
        get_pool.cache_clear()
        try:
            yield cursor, values
        finally:
            if get_pool.cache_info().currsize:
                get_pool().close(force=True)
            get_pool.cache_clear()


def test_seed_references_movements_and_quota(oracle_demo):
    cursor, _ = oracle_demo
    cursor.execute("SELECT COUNT(*) FROM persona WHERE ci LIKE 'DEMO-SIG-%'")
    assert cursor.fetchone() == (1000,)
    cursor.execute("SELECT COUNT(*) FROM vehiculo WHERE placa LIKE 'DS-%'")
    assert cursor.fetchone() == (1500,)
    cursor.execute("SELECT COUNT(*),COUNT(DISTINCT departamento) FROM estacion_servicio WHERE codigo LIKE 'DEMO-SIG-%'")
    assert cursor.fetchone() == (20, 9)
    cursor.execute("""
        SELECT COUNT(*), MIN(c.fecha_fin), MAX(c.fecha_fin)
          FROM carga_combustible c JOIN solicitud_carga s ON s.id_solicitud=c.id_solicitud
          JOIN movimiento_inventario m ON m.id_carga=c.id_carga AND m.tipo='SALIDA' AND m.litros=c.litros_reales
         WHERE s.codigo_operacion LIKE 'SIG-H-%'
    """)
    count, first, last = cursor.fetchone()
    assert count == 50000
    assert (last - first).days >= 183
    cursor.execute("SELECT COUNT(*) FROM cupo_semanal WHERE litros_consumidos>litros_asignados")
    assert cursor.fetchone() == (0,)


def test_concurrent_reservations_and_idempotent_partial_dispatch(oracle_demo):
    if os.environ.get("SIGES_ORACLE_TEST_WRITES") != "1":
        pytest.skip("Se requiere habilitar escrituras en el esquema sintético de pruebas")
    cursor, values = oracle_demo
    cursor.execute("""
        SELECT m.id_manguera,m.id_tanque FROM manguera m JOIN tanque_estacion t ON t.id_tanque=m.id_tanque
          JOIN estacion_servicio e ON e.id_estacion=t.id_estacion
         WHERE e.codigo='DEMO-SIG-01' AND m.codigo='M1'
    """)
    nozzle, tank = cursor.fetchone()

    def stock():
        cursor.execute("SELECT saldo_estimado_l FROM tanque_estacion WHERE id_tanque=:id", id=tank)
        return cursor.fetchone()[0]

    before = stock()
    data = {"ci": "DEMO-SIG-0001", "placa": "DS-0001", "rfid": "DEMO-RFID-0001",
            "id_manguera": nozzle, "litros": "4.50", "evidencia": "ALTERNATIVA_SIMULADA"}
    first, second = (f"SIG-TEST-{uuid4()}" for _ in range(2))
    with TestClient(app) as client:
        login = client.post("/api/v1/login", json={"usuario": values["OPERATOR"], "clave": values["OPERATOR_PASSWORD"]})
        assert login.status_code == 200
        preview = client.post("/api/v1/pos/estimar", json=data)
        assert preview.status_code == 200
        assert [row["tarifa_aplicada"] for row in preview.json()["detalles"]] == ["INTERNACIONAL"]
        assert stock() == before
        with ThreadPoolExecutor(max_workers=2) as workers:
            def reserve(code):
                return code, client.post("/api/v1/pos/autorizar", json={**data, "codigo": code})
            attempts = list(workers.map(reserve, (first, second)))
        assert sorted(result.status_code for _, result in attempts) == [201, 409]
        selected = next(code for code, result in attempts if result.status_code == 201)
        assert stock() == before
        dispatched = client.post(f"/api/v1/pos/{selected}/confirmar", json={"litros_reales": "2.25"})
        replay = client.post(f"/api/v1/pos/{selected}/confirmar", json={"litros_reales": "2.25"})
        assert dispatched.status_code == replay.status_code == 200
        assert dispatched.json()["id_carga"] == replay.json()["id_carga"]
        assert stock() == before - 2.25
        cookie = client.cookies.get("session")
        assert client.post("/api/v1/logout").status_code == 200
        assert client.get("/api/v1/me", headers={"Cookie": f"session={cookie}"}).status_code == 401
