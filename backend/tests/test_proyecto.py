from datetime import date, datetime
from io import BytesIO
import os
from pathlib import Path
import re
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi import HTTPException
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest

from app.core.settings import settings
from app.main import app, current_user
from app.modules import reportes as reports

BASE = "/api/v1/reportes"
START, END = date(2025, 1, 1), date(2025, 7, 31)
PERIOD = {"desde": START.isoformat(), "hasta": END.isoformat()}
KEYS = ["cupos", "concentracion", "cilindradas", "balance", "autonomia", "incrementos",
        "capacidad24", "trayectos", "alertas"]
ADMIN = {"roles": ["ADMIN_CENTRAL"], "id_usuario": 21}


@pytest.fixture
def client():
    app.dependency_overrides[current_user] = lambda: ADMIN
    try:
        with TestClient(app) as browser:
            yield browser
    finally:
        app.dependency_overrides.pop(current_user)


def test_catalog_and_dates(client):
    catalog = client.get(BASE).json()
    assert {r["id"] for r in catalog if r["proyecto"]} == set(KEYS)
    assert list(reports.PROJECT) == KEYS
    assert "Incompleto" in reports.REPORTS["consumo_esperado"].title
    for key in KEYS:
        sql, binds, _ = reports.report_sql(key, ADMIN, START, END)
        hour = 0 if key == "cupos" else 4
        assert binds == {"desde":datetime(2025,1,1,hour), "hasta":datetime(2025,8,1,hour)}
        if key in ("concentracion","cilindradas","incrementos","capacidad24"):
            assert "s.estado='COMPLETADA'" in sql
        if key == "trayectos":
            assert "a.tipo='TRAYECTO_INCOMPATIBLE'" in sql
    assert client.get(BASE+"/proyecto?desde=2025-07-01&hasta=2025-06-01").status_code == 422
    assert client.get(BASE+"/cupos?estacion=7").status_code == 422


@pytest.mark.parametrize("role",["ADMIN_ESTACION","SUPERVISOR","AUDITOR"])
def test_station_scopes(role, client, monkeypatch):
    user = {"roles":[role], "id_usuario":34}
    app.dependency_overrides[current_user] = lambda: user
    with pytest.raises(HTTPException) as error:
        reports.report_sql("cupos",user,START,END)
    assert error.value.status_code == 403
    for kind in KEYS[1:]:
        sql, params, _ = reports.report_sql(kind,user,START,END,estacion=7)
        assert "asignacion_estacion" in sql and "aa.fecha_fin" in sql and "id_estacion=:estacion" in sql
        assert params["alcance_usuario"] == 34 and params["estacion"] == 7
    connection = MagicMock()
    monkeypatch.setattr(reports,"connection",connection)
    cursor = connection.return_value.__enter__.return_value.cursor.return_value
    cursor.fetchone.return_value = None
    for path in ("/proyecto","/balance","/balance/exportar?formato=csv"):
        response = client.get(BASE+path+("&" if "?" in path else "?")+"estacion=7")
        assert response.status_code == 403
    assert client.get(BASE+"/consumo").status_code == 403


@pytest.mark.parametrize("role",["OPERADOR","PROPIETARIO"])
def test_no_manager_access(role, client):
    app.dependency_overrides[current_user] = lambda: {"roles":[role],"id_usuario":4,"id_persona":8}
    assert client.get(BASE+"/proyecto").status_code == 403
    assert client.get(BASE+"/balance").status_code == 403
    if role=="PROPIETARIO":
        sql, params, _ = reports.report_sql("cupos", {"roles":[role],"id_usuario":4,"id_persona":8},START,END)
        assert "c.id_persona=:persona" in sql and params["persona"] == 8


def test_summary_pagination_and_export(client, monkeypatch):
    connection = MagicMock()
    monkeypatch.setattr(reports,"connection",connection)
    cursor = connection.return_value.__enter__.return_value.cursor.return_value
    cursor.fetchone.return_value = (3,)
    cursor.description = [SimpleNamespace(name=k) for k in ("CATEGORIA","LITROS","TOTAL")]
    cursor.__iter__.return_value = [("1800",3,3)]
    result = client.get(BASE+"/proyecto", params=PERIOD)
    assert result.status_code == 200
    assert [row["id"] for row in result.json()["items"]] == KEYS
    assert all(row["valor"]==3 for row in result.json()["items"])
    cursor.description = [SimpleNamespace(name=k) for k in ("SIGES_TOTAL","TANQUE")]
    cursor.__iter__.return_value = [(25,"T2")]
    result = client.get(BASE+"/balance",params={**PERIOD,"estacion":7,"pagina":2,"limite":10})
    assert result.json()["total"] == 25
    assert result.json()["items"] == [{"tanque":"T2"}]
    assert cursor.execute.call_args.args[1]["offset"] == 10
    cursor.description = [SimpleNamespace(name="TANQUE")]
    cursor.__iter__.return_value = [("T2",)]
    for fmt in ("csv","xlsx","pdf"):
        response = client.get(BASE+"/balance/exportar", params={**PERIOD,"estacion":7,"formato":fmt})
        assert response.status_code == 200
        assert cursor.execute.call_args.args[1]["estacion"] == 7
        if fmt=="csv":
            assert "T2" in response.content.decode("utf-8-sig")
        elif fmt=="xlsx":
            assert load_workbook(BytesIO(response.content)).active["A4"].value == "T2"
        else:
            assert response.content.startswith(b"%PDF")


def documented_queries():
    doc = Path(__file__).resolve().parents[2] / "docs" / "defensa-9-indicadores.md"
    return re.findall(r"```sql\n(.*?)\n```", doc.read_text(encoding="utf-8"), re.S)


def test_documented_sql_matches_backend():
    queries = documented_queries()
    assert len(queries) == 9
    for kind, sql in zip(KEYS, queries):
        statement, _, _ = reports.report_sql(kind, ADMIN, START, END)
        assert " ".join(statement.split()) in " ".join(sql.split())


def test_direct_oracle_comparison(client):
    if os.getenv("SIGES_TEST_KPI") != "1" or not settings.oracle_dsn.startswith("127.0.0.1:"):
        pytest.skip("Requiere Oracle local y SIGES_TEST_KPI=1")
    response = client.get(BASE+"/proyecto", params=PERIOD)
    assert response.status_code == 200
    results = {row["id"]:row["valor"] for row in response.json()["items"]}
    with reports.connection() as db:
        cursor = db.cursor()
        for kind, query in zip(KEYS, documented_queries(), strict=True):
            hour = 0 if kind=="cupos" else 4
            cursor.execute(query.rstrip(";"), desde=datetime(2025,1,1,hour), hasta=datetime(2025,8,1,hour))
            value, = cursor.fetchone()
            assert results[kind] == value, kind
            cursor.execute("SELECT COUNT(*) FROM ("+reports.report_sql(kind, ADMIN, START, END)[0]+")",
                           desde=datetime(2025,1,1,hour), hasta=datetime(2025,8,1,hour))
            total, = cursor.fetchone()
            detail = client.get(BASE+"/"+kind,params={**PERIOD,"limite":2})
            assert detail.status_code == 200 and detail.json()["total"] == total
        cursor.execute("""SELECT COUNT(*) FROM solicitud_carga s JOIN carga_combustible c
            ON c.id_solicitud=s.id_solicitud WHERE s.estado='COMPLETADA'
            AND REGEXP_LIKE(s.codigo_operacion,'^SIG-H-[0-9]{6}$')
            AND c.fecha_fin>=TIMESTAMP '2025-01-01 04:00:00' AND c.fecha_fin<TIMESTAMP '2025-08-01 04:00:00'""")
        assert cursor.fetchone() == (50000,)

        # El mismo filtro debe producir iguales cifras para la estación compartida.
        cursor.execute("""SELECT a.id_usuario,a.id_estacion FROM asignacion_estacion a
            JOIN usuario_rol ur ON ur.id_usuario=a.id_usuario JOIN rol r ON r.id_rol=ur.id_rol
            JOIN usuario_sistema u ON u.id_usuario=a.id_usuario
            WHERE r.nombre='SUPERVISOR' AND u.estado='ACTIVO'
            AND a.fecha_inicio<=TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))
            AND (a.fecha_fin IS NULL OR a.fecha_fin>TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE)))
            FETCH FIRST 1 ROW ONLY""")
        supervisor, station = cursor.fetchone()
        filters = {**PERIOD,"estacion":station}
        national = client.get(BASE+"/proyecto", params=filters).json()["items"]
        app.dependency_overrides[current_user] = lambda: {"roles":["SUPERVISOR"],"id_usuario":supervisor}
        regional = client.get(BASE+"/proyecto", params=filters).json()["items"]
        assert regional == [item for item in national if item["id"]!="cupos"]
        cursor.execute("""SELECT e.id_estacion FROM estacion_servicio e WHERE NOT EXISTS (
            SELECT 1 FROM asignacion_estacion a WHERE a.id_estacion=e.id_estacion AND a.id_usuario=:supervisor)
            FETCH FIRST 1 ROW ONLY""", supervisor=supervisor)
        other, = cursor.fetchone()
        assert client.get(BASE+"/proyecto",params={**PERIOD,"estacion":other}).status_code == 403
