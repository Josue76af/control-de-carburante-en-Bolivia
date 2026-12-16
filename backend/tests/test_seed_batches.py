"""Copia relacional sintética en memoria, sin DSN, credenciales reales ni Oracle."""
import csv
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

import oracledb
import pytest
from pwdlib import PasswordHash

import seed_owner_accounts as seed


class Copy:
    """Adapta solo el dialecto y permite cortar antes o después del commit real."""
    autocommit = False

    def __init__(self, total=996, owners=6):
        self.conn = sqlite3.connect(":memory:")
        self.conn.create_function("TO_CHAR", 2, lambda n, _: f"{n:08d}")
        self.conn.create_function("SYS_CONTEXT", 2, lambda _, key: key + "_ENSAYO")
        self.conn.executescript("""
            CREATE TABLE dual (user TEXT);
            INSERT INTO dual VALUES ('CARBURANTES');
            CREATE TABLE web_schema_version(version_num INTEGER PRIMARY KEY);
            INSERT INTO web_schema_version VALUES(12),(13);
            CREATE TABLE rol(id_rol INTEGER PRIMARY KEY, nombre TEXT);
            INSERT INTO rol VALUES(1,'PROPIETARIO'),(2,'OPERADOR');
            CREATE TABLE persona(id_persona INTEGER PRIMARY KEY, ci TEXT UNIQUE,
                semilla_num INTEGER, estado TEXT, nombres TEXT, apellidos TEXT);
            CREATE TABLE usuario_sistema(id_usuario INTEGER PRIMARY KEY, usuario TEXT UNIQUE,
                nombre_completo TEXT, hash_credencial TEXT, estado TEXT DEFAULT 'ACTIVO');
            CREATE TABLE usuario_rol(id_usuario INTEGER PRIMARY KEY,id_rol INTEGER);
            INSERT INTO usuario_rol VALUES(1,2);
            CREATE TABLE web_usuario_persona(id_usuario INTEGER PRIMARY KEY,id_persona INTEGER UNIQUE);
            CREATE TABLE auditoria_funcional(usuario_bd TEXT,accion TEXT,objeto TEXT,id_registro TEXT,motivo_evento TEXT);
        """)
        self.conn.executemany("INSERT INTO usuario_sistema(usuario) VALUES(?)",
                              [(f"existente{i}",) for i in range(total)])
        self.conn.executemany("INSERT INTO persona VALUES(?,?,?,'ACTIVO','Caso','Prueba')",
                              [(n, f"{n:08d}", n) for n in range(1, owners+1)])
        self.conn.commit()
        self.commits = []
        self.cut = None
        self.fail_audit = None
        self.locks = 0

    def cursor(self):
        self.current = self.conn.cursor()
        return self

    def var(self, *_):
        return Mock()

    def execute(self, sql, **params):
        if "FOR UPDATE" in sql:
            self.locks += 1
            sql = sql.replace(" FOR UPDATE", "")
        if "RETURNING id_usuario" in sql:
            var = params.pop("cuenta")
            self.current.execute(sql.split(" RETURNING")[0], params)
            var.getvalue.return_value = [self.current.lastrowid]
            return
        if "INSERT INTO auditoria_funcional" in sql:
            if self.fail_audit == self.count("usuario_sistema"):
                raise oracledb.IntegrityError(SimpleNamespace(code=1, message="detalle privado"))
            sql = sql.replace("VALUES(USER,", "VALUES('CARBURANTES',")
        self.current.execute(sql, params)

    def fetchone(self):
        return self.current.fetchone()

    def fetchall(self):
        return self.current.fetchall()

    def count(self, table):
        return self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def commit(self):
        if self.cut == "before":
            raise KeyboardInterrupt
        self.conn.commit()
        self.commits.append(self.count("usuario_sistema"))
        if self.cut == "after":
            raise oracledb.DatabaseError(SimpleNamespace(code=3113, message="detalle privado"))

    def rollback(self):
        self.conn.rollback()


@pytest.fixture
def output():
    with TemporaryDirectory() as directory:
        yield Path(directory) / "propietarios-nuevo.csv"


def check_export(db, output, size):
    with output.open(encoding="utf-8", newline="") as handle:
        records = list(csv.DictReader(handle))
    assert len(records) == size
    assert len({r["contrasena"] for r in records}) == size
    assert len({r["usuario"] for r in records}) == size
    assert db.count("web_usuario_persona") == db.count("auditoria_funcional") == size
    assert db.count("usuario_rol") == size + 1
    assert db.conn.execute("SELECT id_rol FROM usuario_rol WHERE id_usuario=1").fetchone() == (2,)
    assert not seed_path(output).exists()
    if os.name == "posix":
        assert output.stat().st_mode & 0o777 == 0o600


def seed_path(output):
    return output.with_name("." + output.name + ".seed-journal")


@pytest.mark.parametrize("moment,expected", [("before", 996), ("after", 998)])
def test_interrupted_commit_resume(moment, expected, output, capsys):
    db = Copy()
    db.cut = moment
    assert seed.run(db, output, 2) == 1
    assert db.count("usuario_sistema") == expected
    assert seed_path(output).exists() and not output.exists()
    err = capsys.readouterr().err
    assert "etapa=commit" in err and "detalle privado" not in err
    if moment == "after":
        assert "ORA-03113" in err
    db.cut = None
    assert seed.run(db, output, 2) == 0
    assert db.commits == [998, 1000]
    check_export(db, output, 4)
    assert seed.run(db, output, 2) == 1
    assert db.commits == [998, 1000]


def test_interruption_at_target(output):
    db = Copy()
    db.cut = "after"
    assert seed.run(db, output) == 1
    db.cut = None
    assert seed.run(db, output) == 0
    assert db.commits == [1000]
    check_export(db, output, 4)


def test_rollback_second_batch_and_resume(output, capsys):
    db = Copy()
    db.fail_audit = 1000
    assert seed.run(db, output, 2) == 1
    assert db.commits == [998] and db.count("usuario_sistema") == 998
    assert db.count("auditoria_funcional") == 2
    err = capsys.readouterr().err
    assert "etapa=auditoria" in err and "ORA-00001" in err and "detalle privado" not in err
    db.fail_audit = None
    assert seed.run(db, output, 1) == 0
    assert db.commits == [998, 999, 1000]
    check_export(db, output, 4)


@pytest.mark.parametrize("change", ["role", "partial", "password"])
def test_reject_partial_commit_or_wrong_identity(output, change):
    db = Copy()
    db.cut = "after"
    assert seed.run(db, output, 2) == 1
    db.cut = None
    if change == "role":
        db.conn.execute("UPDATE usuario_rol SET id_rol=2 WHERE id_usuario=997")
    elif change == "partial":
        # Inconsistencia simulada solo sobre la copia SQLite efímera.
        db.conn.execute("DELETE FROM web_usuario_persona WHERE id_usuario=997")
        db.conn.execute("DELETE FROM usuario_sistema WHERE id_usuario=997")
    else:
        db.conn.execute("""UPDATE usuario_sistema SET hash_credencial=
            (SELECT hash_credencial FROM usuario_sistema WHERE id_usuario=998) WHERE id_usuario=997""")
    db.conn.commit()
    assert seed.run(db, output) == 1
    assert not output.exists() and seed_path(output).exists()
    assert db.commits == [998]


def test_skip_occupied_and_linked_owners(output):
    db = Copy(total=998)
    db.conn.execute("UPDATE usuario_sistema SET usuario='SIGES_PROP_00000001' WHERE id_usuario=1")
    db.conn.execute("UPDATE usuario_sistema SET usuario='00000002' WHERE id_usuario=2")
    db.conn.execute("INSERT INTO web_usuario_persona VALUES(3,3)")
    db.conn.commit()
    assert seed.run(db, output) == 0
    assert db.conn.execute("SELECT id_persona FROM web_usuario_persona ORDER BY 1").fetchall() == [(3,), (4,), (5,)]


def test_disk_error_before_commit(output, monkeypatch):
    db = Copy()
    monkeypatch.setattr(seed.os, "fsync", Mock(side_effect=OSError("privado")))
    assert seed.run(db, output) == 1
    assert not db.commits and db.count("usuario_sistema") == 996 and not output.exists()


def test_csv_publish_failure_recover_without_more_inserts(output, monkeypatch):
    db = Copy(total=999)
    with monkeypatch.context() as patch:
        patch.setattr(seed.os, "link", Mock(side_effect=OSError("privado")))
        assert seed.run(db, output) == 1
    assert seed_path(output).exists() and not output.exists()
    assert seed.run(db, output) == 0
    assert db.commits == [1000]
    check_export(db, output, 1)


def test_wrong_pdb_and_insufficient_candidates(output):
    db = Copy(total=998, owners=1)
    assert seed.run(db, output, expected_pdb="OTRA_PDB") == 1
    assert db.locks == 0
    assert seed.run(db, output, expected_pdb="CON_NAME_ENSAYO") == 1
    assert not db.commits and not output.exists() and not seed_path(output).exists()


def test_confirmed_account_missing_stops_before_more_writes(output):
    db = Copy(total=997)
    db.fail_audit = 1000
    assert seed.run(db, output, 1) == 1
    assert db.commits == [998, 999]
    db.fail_audit = None
    db.conn.execute("DELETE FROM web_usuario_persona WHERE id_usuario=998")
    db.conn.execute("DELETE FROM usuario_sistema WHERE id_usuario=998")
    db.conn.commit()
    assert seed.run(db, output, 1) == 1
    assert db.commits == [998, 999] and not output.exists()


def test_wrong_database_journal_and_damaged_file(output):
    db = Copy(total=999)
    db.cut = "before"
    assert seed.run(db, output) == 1
    db.cut = None
    db.conn.create_function("SYS_CONTEXT", 2, lambda _, key: key + "_OTRA")
    assert seed.run(db, output) == 1
    seed_path(output).write_text("{", encoding="utf-8")
    assert seed.run(db, output) == 1
    assert not db.commits and not output.exists()


def test_old_file_and_dry_run(output, capsys):
    db = Copy(total=26, owners=999)
    output.write_text("anterior", encoding="utf-8")
    assert seed.run(db) == 0
    assert "elegibles=999 altas=974" in capsys.readouterr().out
    assert not db.locks and not db.commits
    assert seed.run(db, output) == 1
    assert output.read_text(encoding="utf-8") == "anterior"
    assert not seed_path(output).exists() and db.count("usuario_sistema") == 26


def test_full_copy(output, monkeypatch):
    db = Copy(total=26, owners=999)
    if os.getenv("SIGES_TEST_FULL_ARGON2") != "1":
        # Solo este caso masivo acelera los hashes en la suite habitual.
        from pwdlib.hashers.argon2 import Argon2Hasher
        fast = PasswordHash((Argon2Hasher(memory_cost=1024, time_cost=1, parallelism=1),))
        monkeypatch.setattr(seed.PasswordHash, "recommended", lambda: fast)
    assert seed.run(db, output) == 0
    assert db.commits == list(range(76, 977, 50)) + [1000]
    assert db.locks == 21 and db.count("persona") == 999
    check_export(db, output, 974)
    assert seed.run(db, output.with_name("otro.csv")) == 0
    assert not output.with_name("otro.csv").exists()
