"""Cuentas de propietarios sintéticos. Sin --apply solo se consulta Oracle."""
import argparse
import csv
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile

import oracledb
from pwdlib import PasswordHash
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


TARGET = 1000
ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent if ROOT.name == "backend" else ROOT


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO / ".env", extra="ignore", hide_input_in_errors=True)
    oracle_admin_user: str
    oracle_admin_password: SecretStr
    oracle_dsn: str


class Conflict(Exception):
    """No publicar ni regenerar cuando hay evidencia contradictoria."""


class InsertFailure(Exception):
    """Conserva la etapa local sin copiar el mensaje del servidor."""


def inventory(cursor):
    cursor.execute("SELECT COUNT(*) FROM usuario_sistema")
    total, = cursor.fetchone()
    cursor.execute("""SELECT p.id_persona,p.ci,p.nombres||' '||p.apellidos
        FROM persona p WHERE p.semilla_num BETWEEN 1 AND 1000 AND p.estado='ACTIVO'
          AND p.ci=TO_CHAR(p.semilla_num,'FM00000000')
          AND NOT EXISTS (SELECT 1 FROM web_usuario_persona w WHERE w.id_persona=p.id_persona)
          AND NOT EXISTS (SELECT 1 FROM usuario_sistema u
            WHERE LOWER(u.usuario) IN ('siges_prop_'||p.ci,p.ci))
        ORDER BY p.semilla_num""")
    return total, cursor.fetchall()


def plan(cursor):
    total, eligible = inventory(cursor)
    return total, eligible[:max(0, TARGET-total)]


def sync_directory(directory):
    if os.name == "posix":
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def write_private(path, write, *, replace=False):
    # La publicación final usa un enlace exclusivo. Nunca se trunca un CSV.
    fd, name = tempfile.mkstemp(dir=path.parent, suffix=".seed-tmp")
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as handle:
            write(handle)
            handle.flush()
            os.fsync(handle.fileno())
        if replace:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)
        sync_directory(path.parent)
    finally:
        tmp.unlink(missing_ok=True)


def journal_path(output):
    directory = output.parent.resolve(strict=True)
    if (directory.is_relative_to(REPO) or output.suffix.lower() != ".csv"
            or output.is_symlink() or output.exists()):
        raise Conflict
    journal = directory / ("." + output.name + ".seed-journal")
    if journal.is_symlink() or (journal.exists() and not journal.is_file()):
        raise Conflict
    if os.name == "posix":
        if directory.stat().st_uid != os.geteuid() or directory.stat().st_mode & 0o077:
            raise Conflict
        if journal.exists() and (journal.stat().st_uid != os.geteuid() or journal.stat().st_mode & 0o077):
            raise Conflict
    return journal


def insert_owner(cursor, candidate, role, hasher):
    person, ci, name = candidate
    password = secrets.token_urlsafe(24)
    encoded = hasher.hash(password)
    if not encoded.startswith("$argon2id$"):
        raise Conflict
    stage = "cuenta"
    try:
        account = cursor.var(oracledb.NUMBER)
        cursor.execute("""INSERT INTO usuario_sistema(usuario,nombre_completo,hash_credencial)
            VALUES(:login,:nombre,:credencial) RETURNING id_usuario INTO :cuenta""",
            login="siges_prop_"+ci, nombre=name[:150], credencial=encoded, cuenta=account)
        key = int(account.getvalue()[0])
        stage = "asignacion_rol"
        cursor.execute("INSERT INTO usuario_rol(id_usuario,id_rol) VALUES(:cuenta,:rol)", cuenta=key, rol=role)
        stage = "vinculo"
        cursor.execute("INSERT INTO web_usuario_persona(id_usuario,id_persona) VALUES(:cuenta,:persona)",
                       cuenta=key, persona=person)
        stage = "auditoria"
        cursor.execute("""INSERT INTO auditoria_funcional(usuario_bd,accion,objeto,id_registro,motivo_evento)
            VALUES(USER,'INSERT','USUARIO_SISTEMA',:registro,'SEMILLA_PROPIETARIO')""", registro=str(key))
    except oracledb.Error as error:
        raise InsertFailure(stage) from error
    return [person, ci, key, password]


def reconcile(cursor, state, eligible, hasher):
    # La fila 012 ya está bloqueada. Una transacción anterior no puede seguir
    # pendiente de commit al consultar estas cuentas desde una conexión nueva.
    free = {(person, ci) for person, ci, _ in eligible}
    confirmed = state["confirmed"]
    pending = state["pending"]
    seen = set()
    present = 0
    for index, (person, ci, key, password) in enumerate(confirmed + pending):
        if index % 50 == 0:
            print(f"Conciliando registro {index+1} de {len(confirmed)+len(pending)}.", flush=True)
        if ci in seen or len(ci) != 8 or not ci.isascii() or not ci.isdigit():
            raise Conflict
        seen.add(ci)
        cursor.execute("""SELECT u.id_usuario,w.id_persona,p.ci,r.nombre,u.hash_credencial,LOWER(u.usuario),
                                 u.estado,p.estado
            FROM usuario_sistema u
            LEFT JOIN web_usuario_persona w ON w.id_usuario=u.id_usuario
            LEFT JOIN persona p ON p.id_persona=w.id_persona
            LEFT JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
            LEFT JOIN rol r ON r.id_rol=ur.id_rol
            WHERE LOWER(u.usuario) IN (:login,:ci) OR u.id_usuario=:cuenta""",
            login="siges_prop_"+ci, ci=ci, cuenta=key)
        rows = cursor.fetchall()
        if not rows and (person, ci) in free:
            if index < len(confirmed):
                raise Conflict
            continue
        if len(rows) != 1:
            raise Conflict
        uid, pid, actual_ci, role, encoded, login, active, owner_active = rows[0]
        if ((uid, pid, actual_ci, role, active, owner_active)
                != (key, person, ci, "PROPIETARIO", "ACTIVO", "ACTIVO")
                or login != "siges_prop_" + ci or not hasher.verify(password, encoded)):
            raise Conflict
        present += 1
    if present == len(seen):
        confirmed.extend(pending)
    elif present != len(confirmed):
        raise Conflict
    state["pending"] = []
    return present


def write_csv(handle, records):
    writer = csv.writer(handle)
    writer.writerow(["usuario", "rol", "contrasena"])
    for _, ci, _, password in records:
        writer.writerow([ci, "PROPIETARIO", password])


def read_journal(path, identity, *, started):
    if not path.exists():
        if started:
            raise Conflict
        return {"database": identity, "confirmed": [], "pending": [], "batches": 0}
    state = json.loads(path.read_text(encoding="utf-8"))
    if (state["database"] != identity or not state["pending"]
            or not isinstance(state["batches"], int) or state["batches"] < 0
            or len(state["confirmed"]) + len(state["pending"]) > TARGET):
        raise Conflict
    return state


def run(db, output=None, batch_size=50, expected_pdb=None):
    stage = "identidad"
    batch = 0
    try:
        cursor = db.cursor()
        cursor.execute("""SELECT SYS_CONTEXT('USERENV','DB_UNIQUE_NAME'),
                                 SYS_CONTEXT('USERENV','CON_NAME'), USER FROM dual""")
        identity = list(cursor.fetchone())
        if (identity[2] != "CARBURANTES" or not all(identity)
                or (expected_pdb is not None and identity[1] != expected_pdb.upper())):
            raise Conflict
        stage = "inventario"
        if output is None:
            total, eligible = inventory(cursor)
            count = min(max(0, TARGET-total), len(eligible))
            print(f"Simulación. Existentes={total} elegibles={len(eligible)} altas={count} total={total+count}")
            return 0
        if db.autocommit or not 1 <= batch_size <= TARGET:
            raise Conflict
        hasher = PasswordHash.recommended()
        last_written = None
        while True:
            stage = "bloqueo"
            cursor.execute("SELECT version_num FROM web_schema_version WHERE version_num=12 FOR UPDATE")
            if not cursor.fetchone():
                raise Conflict
            cursor.execute("SELECT version_num FROM web_schema_version WHERE version_num=13")
            if not cursor.fetchone():
                raise Conflict
            stage = "inventario"
            total, eligible = inventory(cursor)
            count = min(max(0, TARGET-total), len(eligible))
            stage = "archivo_privado"
            journal = journal_path(output)
            state = read_journal(journal, identity, started=last_written is not None)
            batch = state["batches"] + 1
            stage = "reconciliacion"
            if last_written == state and count:
                # El commit local respondió y nadie ha cambiado el diario.
                state["confirmed"].extend(state["pending"])
                state["pending"] = []
                state["batches"] += 1
            elif state["confirmed"] or state["pending"]:
                previous = len(state["confirmed"])
                recovered = reconcile(cursor, state, eligible, hasher)
                if recovered > previous:
                    state["batches"] += 1
                print(f"Reconciliación: {recovered} altas verificadas.", flush=True)
            if total + count < TARGET:
                stage = "elegibles_insuficientes"
                raise Conflict
            if not count:
                if state["confirmed"]:
                    stage = "publicacion_csv"
                    write_private(output, lambda f: write_csv(f, state["confirmed"]))
                    journal.unlink()
                    sync_directory(output.parent)
                db.rollback()  # Liberar solo la lectura FOR UPDATE final.
                print(f"Total={total}. Altas verificadas en esta serie={len(state['confirmed'])}.", flush=True)
                return 0
            batch = state["batches"] + 1
            stage = "rol"
            cursor.execute("SELECT id_rol FROM rol WHERE nombre='PROPIETARIO'")
            role, = cursor.fetchone()
            size = min(count, batch_size)
            print(f"Lote {batch}: existentes={total} elegibles={len(eligible)} altas={size}", flush=True)
            stage = "generacion"
            state["pending"] = [insert_owner(cursor, row, role, hasher) for row in eligible[:size]]
            stage = "persistencia_previa"
            write_private(journal, lambda f: json.dump(state, f), replace=True)
            stage = "commit"
            db.commit()
            last_written = state
            stage = "progreso"
            print(f"Lote {batch} confirmado: {size} altas. Total previsto={total+size}/{TARGET}.", flush=True)
    except (Exception, KeyboardInterrupt) as error:
        report(stage, batch, error)
        if output is not None:
            try:
                db.rollback()
            except (Exception, KeyboardInterrupt) as rollback_error:
                report("rollback", batch, rollback_error)
        return 1


def report(stage, batch, error):
    if isinstance(error, InsertFailure):
        stage, error = error.args[0], error.__cause__
    code = getattr(error.args[0], "code", None) if isinstance(error, oracledb.Error) and error.args else None
    oracle = f"ORA-{code:05d}" if isinstance(code, int) and code > 0 else "sin_codigo"
    print(f"Error etapa={stage} lote={batch} oracle={oracle}. Revisar antes de reanudar.",
          file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    parser.add_argument("--credentials-out", type=Path)
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--expect-pdb", help="Abortar si la PDB conectada no coincide")
    args = parser.parse_args()
    if not 1 <= args.batch_size <= TARGET:
        parser.error("--batch-size debe estar entre 1 y 1000")
    if args.apply and not args.credentials_out:
        parser.error("Indique --credentials-out en un directorio privado")
    stage = "configuracion"
    try:
        settings = Settings()
        if settings.oracle_admin_user.upper() != "CARBURANTES":
            raise Conflict
        stage = "conexion"
        with oracledb.connect(user=settings.oracle_admin_user,
                              password=settings.oracle_admin_password.get_secret_value(),
                              dsn=settings.oracle_dsn) as db:
            stage = "cierre"
            return run(db, args.credentials_out if args.apply else None, args.batch_size, args.expect_pdb)
    except (Exception, KeyboardInterrupt) as error:
        report(stage, 0, error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
