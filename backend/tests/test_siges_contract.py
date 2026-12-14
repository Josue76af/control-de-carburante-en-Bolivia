from datetime import date
from decimal import Decimal
from io import BytesIO

from fastapi import HTTPException
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest

from app.core.access import operation_scope, station_scope
from app.core.settings import settings
from app.main import app
from app.modules.reportes import format_export
from app.modules.reservas import distance_km, enforce_reserved_price, receipt_pdf


def test_oracle_contract_and_csrf():
    with TestClient(app) as client:
        config = client.get("/api/v1/config")
        assert config.json()["mode"] == "oracle"
        assert config.headers["cache-control"] == "no-store"
        assert client.get("/api/v1/me").status_code == 401
        rejected = client.post("/api/v1/login", headers={"Origin": "https://otro-ejemplo.invalid"},
                               json={"usuario": "usuario", "clave": "ejemplo"})
        assert rejected.status_code == 403
        schema = client.get("/api/openapi.json").json()
        assert "/api/v1/pos/autorizar" in schema["paths"]
        assert "/api/v1/reportes/{tipo}/exportar" in schema["paths"]


def test_database_unavailability_and_disabled_simulator(monkeypatch):
    from app.main import current_user

    monkeypatch.setattr(settings, "oracle_password", "")
    monkeypatch.setattr(settings, "oracle_simulation_enabled", False)
    app.dependency_overrides[current_user] = lambda: {"id_usuario": 1, "roles": ["OPERADOR"]}
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/health").status_code == 503
            response = client.post("/api/v1/pos/estimar", json={
                "ci": "00000001", "placa": "0001BOL", "rfid": "00000001",
                "id_manguera": 1, "litros": "5.20", "evidencia": "HUELLA_SIMULADA",
            })
            assert response.status_code == 503
            assert "deshabilitado" in response.json()["detail"]
    finally:
        app.dependency_overrides.pop(current_user, None)


def test_station_scope_and_personal_scope():
    admin = {"roles": ["ADMIN_CENTRAL"], "id_usuario": 9}
    auditor = {"roles": ["AUDITOR"], "id_usuario": 5}
    owner = {"roles": ["PROPIETARIO"], "id_persona": 30}
    assert station_scope(admin, "e.id_estacion") == ("1=1", {})
    sql, params = station_scope(auditor, "e.id_estacion")
    assert "aa.id_estacion=e.id_estacion" in sql and "aa.fecha_fin" in sql
    assert params == {"alcance_usuario": 5}
    assert operation_scope(owner) == ("s.id_persona=:alcance_persona", {"alcance_persona": 30})


def test_partial_confirmation_keeps_the_reserved_tariff():
    quote = {"litros_sub": 8, "tarifa_sub": 3.7, "tarifa_int": 8}
    data = {"litros_reales": "6.50", "detalles": [
        {"tarifa_aplicada": "SUBVENCIONADO", "litros": Decimal("6.50"), "precio_unitario_bs": 3.7}
    ]}
    enforce_reserved_price(data, quote)
    data["detalles"][0]["precio_unitario_bs"] = 5
    with pytest.raises(HTTPException, match="tarifas"):
        enforce_reserved_price(data, quote)


def test_geodesic_distance_between_departments():
    assert distance_km(-17.39, -66.15, -17.39, -66.15) == 0
    assert 200 < distance_km(-17.39, -66.15, -16.50, -68.15) < 300


def test_binary_exports_and_formula_protection():
    day = date(2026, 12, 7)
    data = [{"estacion": "=1+1", "litros": Decimal("6.50")}]
    csv, _ = format_export("csv", "Consumo", ("estacion", "litros"), data, day, day)
    assert "'=1+1,6.50" in csv.decode("utf-8-sig")
    excel, _ = format_export("xlsx", "Consumo", ("estacion", "litros"), data, day, day)
    workbook = load_workbook(BytesIO(excel))
    assert workbook.active["A4"].data_type == "s"
    assert workbook.active["B4"].value == 6.5
    report, mime = format_export("pdf", "Consumo", ("estacion", "litros"), data, day, day)
    assert mime == "application/pdf" and report.startswith(b"%PDF")
    receipt = receipt_pdf({
        "codigo_operacion": "SIM-0001", "fecha_fin": "2026-12-07T10:10:00", "estacion": "Estación de prueba",
        "operador": "Operador de prueba", "placa": "DS-0001", "litros_reales": 6.5,
        "monto_total_bs": 24.05, "detalles": [{"tarifa_aplicada": "SUBVENCIONADO", "litros": 6.5,
                                              "precio_unitario_bs": 3.7, "subtotal_bs": 24.05}],
    })
    assert receipt.startswith(b"%PDF") and b"/Subtype /Image" in receipt
