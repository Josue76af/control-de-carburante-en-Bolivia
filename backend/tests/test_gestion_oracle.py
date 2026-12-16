"""Ensayo de la 013 con CARBURANTES_API en una copia local, sin commits de negocio."""
from contextlib import contextmanager
import csv
import os
from pathlib import Path
import secrets
from types import SimpleNamespace

import oracledb
from fastapi.testclient import TestClient
import pytest

from app.core.settings import settings
from app.database.oracle import connection
from app.main import app
from app.modules import auth, gestion

BASE = "/api/v1/administracion/gestion"


def test_gestion_oracle(monkeypatch):
    file = os.getenv("SIGES_QA_CUENTAS")
    if (not file or os.getenv("SIGES_TEST_GESTION") != "1"
            or not settings.oracle_dsn.startswith("127.0.0.1:")
            or settings.oracle_user.upper() != "CARBURANTES_API"):
        pytest.skip("Requiere una copia local con la 013 y SIGES_TEST_GESTION=1")
    with Path(file).open(encoding="utf-8", newline="") as stream:
        admin = next(row for row in csv.DictReader(stream) if row["rol"] == "ADMIN_CENTRAL")
    with connection() as db, TestClient(app) as client, TestClient(app) as owner:
        cursor = db.cursor()

        def scalar(sql, **params):
            cursor.execute(sql, params)
            return cursor.fetchone()[0]

        assert scalar("SELECT COUNT(*) FROM persona WHERE semilla_num IS NOT NULL") == 1000
        assert scalar("""SELECT COUNT(*) FROM usuario_sistema u JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
            JOIN rol r ON r.id_rol=ur.id_rol WHERE r.nombre='ADMIN_CENTRAL' AND u.estado='ACTIVO'""") == 1

        @contextmanager
        def transaction():
            # Compartir la misma transacción y revertir cada petición fallida.
            cursor.execute("SAVEPOINT antes_peticion")
            try:
                yield SimpleNamespace(cursor=db.cursor, commit=lambda: None)
            except Exception:
                cursor.execute("ROLLBACK TO antes_peticion")
                raise

        monkeypatch.setattr(gestion, "connection", transaction)
        monkeypatch.setattr(auth, "connection", transaction)

        def login(browser, username, password):
            return browser.post("/api/v1/login", json={"usuario":username,"clave":password}).status_code

        def counts():
            return [scalar("SELECT COUNT(*) FROM "+table) for table in (
                "persona", "usuario_sistema", "vehiculo", "carga_combustible", "cupo_semanal",
                "movimiento_inventario", "politica_subvencion", "auditoria_funcional")]

        before = counts()
        status = login(client, admin["usuario"], admin["contrasena"])
        assert status == 200
        admin_id = client.get("/api/v1/me").json()["id_usuario"]
        assert client.post(f"{BASE}/usuarios/{admin_id}/estado", json={"estado":"INACTIVO"}).status_code == 409
        ci = str(80000000 + secrets.randbelow(10000000))
        # La IP excede los 64 caracteres de auditoría después del INSERT en PERSONA.
        with pytest.raises(oracledb.DatabaseError) as failure:
            cursor.callproc("prc_siges_gestion", [
                auth.digest(client.cookies["session"]), "ALTA_PERSONA", None, "José", "Prueba",
                None, None, ci, None, None, None, None, None, "x"*65, cursor.var(oracledb.NUMBER),
            ])
        assert failure.value.args[0].code == 12899
        assert scalar("SELECT COUNT(*) FROM persona WHERE ci=:ci", ci=ci) == 0
        person = {"ci":ci, "nombres":"José", "apellidos":"Prueba"}
        created = client.post(BASE+"/propietarios", json=person)
        assert created.status_code == 201
        person_id = created.json()["id"]
        assert client.post(BASE+"/propietarios", json=person).status_code == 409
        assert client.get(f"{BASE}/propietarios/{person_id}").json()["vehiculos"] == []
        account = {"ci":ci, "nombre_completo":"José Prueba", "usuario":"qa_"+ci,
                   "clave":secrets.token_urlsafe(24), "rol":"PROPIETARIO"}
        result = client.post(BASE+"/usuarios", json=account)
        assert result.status_code == 201
        key = result.json()["id"]
        url = f"{BASE}/usuarios/{key}"
        duplicate = client.post(BASE+"/usuarios",json=account).status_code
        assert duplicate == 409
        status = login(owner,ci,account["clave"])
        assert status == 200
        assert owner.get("/api/v1/me").json()["id_persona"] == person_id
        assert client.post(url+"/estado",json={"estado":"BLOQUEADO"}).status_code == 200
        assert client.post(url+"/estado",json={"estado":"ACTIVO"}).status_code == 200
        assert owner.get("/api/v1/me").status_code == 401
        status = login(owner,ci,account["clave"])
        assert status == 200
        changed = client.post(url+"/clave",json={"clave":secrets.token_urlsafe(24)})
        assert changed.status_code == 200
        assert owner.get("/api/v1/me").status_code == 401
        assert scalar("""SELECT COUNT(*) FROM auditoria_funcional WHERE objeto='USUARIO_SISTEMA'
            AND id_registro=:registro AND motivo_evento IN ('CREAR_CUENTA','ESTADO_CUENTA','CLAVE')""",
            registro=str(key)) == 4
        assert counts()[2:-1] == before[2:-1]
        db.rollback()
        assert counts() == before
