from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
import secrets

import oracledb
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import main
from app.core.settings import Settings
from app.database import oracle
from app.database.errors import business_error
from app.modules import auth, consultas, operaciones


@pytest.fixture
def client():
    main.app.dependency_overrides.clear()
    with TestClient(main.app) as api:
        yield api
    main.app.dependency_overrides.clear()


def test_session_and_revocation(client, monkeypatch):
    assert client.get("/api/v1/me").status_code == 401
    db = MagicMock()
    monkeypatch.setattr(auth, "connection", lambda: nullcontext(db))
    cursor = db.cursor.return_value
    cursor.fetchall.return_value = [(1, "web", "Persona", "AUDITOR", None)]
    client.cookies.set("session", secrets.token_urlsafe(32))
    assert client.get("/api/v1/me").status_code == 200
    assert "s.revocada_en IS NULL" in cursor.execute.call_args.args[0]
    cursor.fetchall.return_value = []
    assert client.get("/api/v1/me").status_code == 401


@pytest.mark.parametrize("role,expected", [("AUDITOR", 403), ("ADMIN_ESTACION", 404)])
def test_foreign_station(client, monkeypatch, role, expected):
    main.app.dependency_overrides[auth.current_user] = lambda: dict(roles=[role], id_usuario=3)
    db = MagicMock()
    monkeypatch.setattr(operaciones, "connection", lambda: nullcontext(db))
    cursor = db.cursor.return_value
    cursor.fetchone.return_value = None
    response = client.post("/api/v1/inventario/mediciones", json={"id_tanque": 9, "saldo_fisico_l": 1})
    assert response.status_code == expected
    if role == "ADMIN_ESTACION":
        assert "aa.id_estacion=t.id_estacion" in cursor.execute.call_args.args[0]
        assert cursor.execute.call_args.kwargs == {"id": 9, "alcance_usuario": 3}
    else:
        cursor.execute.assert_not_called()
    db.commit.assert_not_called()


def test_vehicle_bind_owner(client, monkeypatch):
    main.app.dependency_overrides[auth.current_user] = lambda: dict(roles=["PROPIETARIO"], id_persona=7)
    db = MagicMock()
    monkeypatch.setattr(main, "connection", lambda: nullcontext(db))
    assert client.get("/api/v1/vehiculos/A123").status_code == 404
    call = db.cursor.return_value.execute.call_args
    assert "p.id_persona=:titular" in call.args[0] and call.kwargs["titular"] == 7


def test_sql_bind_and_sort():
    cursor = MagicMock()
    cursor.fetchone.return_value = (0,)
    page = consultas.Pagination(buscar="O'Neil", ordenar="nombre,otra")
    consultas.page_result(cursor, "nombre", "persona", "nombre=:busqueda", "1", {}, page)
    for call in cursor.execute.call_args_list:
        sql, binds = call.args
        assert "o'neil" not in sql.lower() and "otra" not in sql
        assert binds["busqueda"] == "o'neil"


def test_validation_privacy_and_origin(client, monkeypatch):
    monkeypatch.setattr(main.settings, "siges_production", True)
    path = "/api/v1/auth/restablecer"
    for headers in ({}, {"origin": "https://otro.invalid"}, {"sec-fetch-site": "cross-site",
                                                             "origin": main.settings.allowed_origin}):
        assert client.post(path, headers=headers).status_code == 403
    response = client.post(path, headers={"origin": main.settings.allowed_origin},
                           json={"token": secrets.token_urlsafe(32), "clave": " " * 12})
    assert response.status_code == 422 and response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"detail"} and isinstance(response.json()["detail"], str)


def test_database_error_and_denied_privilege(client, monkeypatch, caplog):
    def denied():
        raise oracledb.DatabaseError(SimpleNamespace(code=1031, full_code="ORA-01031", message="interno"))
    monkeypatch.setattr(main, "connection", denied)
    main.app.dependency_overrides[auth.current_user] = lambda: dict(roles=["ADMIN_CENTRAL"])
    response = client.get("/api/v1/vehiculos/PRIVADA")
    assert response.status_code == 503 and "interno" not in response.text
    assert "PRIVADA" not in caplog.text.split("HTTP Request")[0]
    error = oracledb.DatabaseError(SimpleNamespace(code=20711, message="interno"))
    assert "interno" not in business_error(error, 207, {}).detail


def test_cookie_logout_and_limit(client, monkeypatch):
    db = MagicMock()
    cursor = db.cursor.return_value
    monkeypatch.setattr(auth, "connection", lambda: nullcontext(db))
    monkeypatch.setattr(auth.settings, "secure_cookies", True)
    password = secrets.token_urlsafe(24)
    account = (2, auth.password_hash.hash(password), "AUDITOR", None)
    monkeypatch.setattr(auth, "find_account", lambda *_: account)
    cursor.fetchone.side_effect = [(0, 0), (0, 0), ("ACTIVO",), (5, 1)]
    body = dict(usuario="prueba", clave=password)
    response = client.post("/api/v1/login", json=body)
    assert response.json() == {"estado": "autenticado"}
    flags = set(response.headers["set-cookie"].lower().split("; ")[1:])
    assert {"secure", "httponly", "samesite=lax", "max-age=28800"} <= flags
    cursor.fetchall.return_value = [(2, "web", "Persona", "AUDITOR", None)]
    client.cookies.clear()
    client.cookies.set("session", secrets.token_urlsafe(32))
    assert client.post("/api/v1/logout").status_code == 200
    assert any("UPDATE web_sesion SET revocada_en" in c.args[0] for c in cursor.execute.call_args_list)
    cursor.fetchone.side_effect = [(0, 0), (5, 1)]
    assert client.post("/api/v1/login", json=body).status_code == 429


def test_transaction_rollback(monkeypatch):
    pool = MagicMock()
    db = pool.acquire.return_value.__enter__.return_value
    monkeypatch.setattr(oracle, "get_pool", lambda: pool)
    with pytest.raises(oracledb.IntegrityError):
        with oracle.connection():
            raise oracledb.IntegrityError()
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_production():
    config = dict(siges_production=True, oracle_user="CARBURANTES_API", secure_cookies=True,
                  allowed_origin="https://siges.invalid", oracle_dsn="db/FREEPDB1",
                  oracle_password=secrets.token_urlsafe(32))
    assert "oracle_password" not in repr(Settings(_env_file=None, **config))
    for bad in [dict(oracle_user="SYS"), dict(oracle_user="CARBURANTES"), dict(secure_cookies=False),
                dict(allowed_origin="http://siges.invalid"), dict(allowed_origin="https://*.invalid")]:
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **(config | bad))
    assert auth.dummy_hash.startswith("$argon2id$")
    root = Path(__file__).resolve().parents[2]
    compose = (root / "deploy/compose.https.yml").read_text(encoding="utf8")
    assert 'SIGES_PRODUCTION: "true"' in compose and 'SECURE_COOKIES: "true"' in compose
    assert "frame-ancestors 'none'" in (root / "frontend/Caddyfile").read_text()
