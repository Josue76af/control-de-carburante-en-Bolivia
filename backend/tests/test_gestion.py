from contextlib import contextmanager
import secrets
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import oracledb
import pytest

from app.main import app
from app.modules import auth, gestion
from seed_owner_accounts import plan

BASE = "/api/v1/administracion/gestion"


@pytest.fixture
def client():
    app.dependency_overrides[auth.current_user] = lambda: {"roles": ["ADMIN_CENTRAL"]}
    try:
        with TestClient(app) as browser:
            browser.cookies.set("session", secrets.token_urlsafe(36))
            yield browser
    finally:
        app.dependency_overrides.pop(auth.current_user)


@pytest.fixture
def db(monkeypatch):
    database = MagicMock()
    database.cursor.return_value.var.return_value.getvalue.return_value = 37

    @contextmanager
    def connect():
        try:
            yield database
        finally:
            database.rollback()

    monkeypatch.setattr(gestion, "connection", connect)
    return database


@pytest.mark.parametrize("role", sorted(auth.ROLES - {"ADMIN_CENTRAL"}))
def test_admin_only(role, client, db):
    app.dependency_overrides[auth.current_user] = lambda: {"roles": [role]}
    for path in ("/usuarios", "/propietarios", "/propietarios/1", "/usuarios/1/estaciones"):
        assert client.get(BASE+path).status_code == 403
    for path in ("/usuarios", "/propietarios", "/usuarios/1/clave", "/usuarios/1/estado",
                 "/propietarios/1/estado", "/propietarios/1", "/usuarios/1"):
        assert client.post(BASE+path, json={}).status_code == 403
    db.cursor.assert_not_called()


def test_owner_and_linked_account(client, db):
    call = db.cursor.return_value.callproc
    result = client.post(BASE+"/propietarios", json={"ci":"00001234","nombres":"Luz","apellidos":"Prueba"})
    assert result.status_code == 201 and result.json() == {"id":37}
    assert call.call_args.args[1][1] == "ALTA_PERSONA"
    password = secrets.token_urlsafe(24)
    result = client.post(BASE+"/usuarios", json={"usuario":"Luz123","nombre_completo":"Luz Prueba",
                        "rol":"PROPIETARIO","ci":"00001234","clave":password})
    assert result.status_code == 201
    args = call.call_args.args[1]
    assert args[7:11] == ["00001234","luz123","PROPIETARIO",None]
    assert args[11].startswith("$argon2id$") and auth.password_hash.verify(password,args[11])
    assert result.json() == {"id":37}
    assert db.commit.call_count == 2


@pytest.mark.parametrize("code,path,data", [
    (20903,"/propietarios",{"ci":"00001234","nombres":"Luz","apellidos":"Prueba"}),
    (20904,"/usuarios",{"usuario":"luz123","nombre_completo":"Luz Prueba","rol":"ADMIN_CENTRAL"}),
    (20906,"/usuarios/1/estado",{"estado":"BLOQUEADO"}),
    (20907,"/usuarios/1/estado",{"estado":"ACTIVO"}),
])
def test_transaction_failure(client, db, code, path, data):
    db.cursor.return_value.callproc.side_effect = oracledb.DatabaseError(SimpleNamespace(code=code))
    if path=="/usuarios":
        data = {**data, "clave":secrets.token_urlsafe(24)}
    response = client.post(BASE+path,json=data)
    assert response.status_code == (404 if code==20907 else 409)
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_scope_validation_and_private_errors(client, db):
    password = secrets.token_urlsafe(24)
    account = {"usuario":"luz123","nombre_completo":"Luz Prueba","clave":password}
    for role in ("OPERADOR","ADMIN_ESTACION","SUPERVISOR","AUDITOR","PROPIETARIO","DBA"):
        response = client.post(BASE+"/usuarios",json={**account,"rol":role})
        assert response.status_code == 422 and password not in response.text
    assert client.post(BASE+"/usuarios/1",json={"nombre_completo":"Luz Prueba","rol":"ADMIN_CENTRAL"}).status_code == 422
    assert client.post(BASE+"/usuarios/1/clave",json={"clave":"corta"}).status_code == 422
    db.cursor.assert_not_called()


def test_seed_target():
    cursor = MagicMock()
    cursor.fetchone.side_effect = [(26,), (1000,)]
    cursor.fetchall.return_value = list(range(999))
    assert len(plan(cursor)[1]) == 974
    assert not plan(cursor)[1]
