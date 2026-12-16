"""Generación opcional sobre la semilla de laboratorio. Sin --apply solo consulta."""
import argparse
import csv
import os
from pathlib import Path
import secrets

import oracledb
from pwdlib import PasswordHash

from seed_demo_accounts import Settings


def plan(cursor):
    cursor.execute("SELECT COUNT(*) FROM usuario_sistema")
    total, = cursor.fetchone()
    cursor.execute("""SELECT p.id_persona,p.ci,p.nombres||' '||p.apellidos
        FROM persona p WHERE p.semilla_num BETWEEN 1 AND 1000 AND p.estado='ACTIVO'
          AND p.ci=TO_CHAR(p.semilla_num,'FM00000000')
          AND NOT EXISTS (SELECT 1 FROM web_usuario_persona w WHERE w.id_persona=p.id_persona)
          AND NOT EXISTS (SELECT 1 FROM usuario_sistema u
            WHERE LOWER(u.usuario) IN ('siges_prop_'||p.ci,p.ci))
        ORDER BY p.semilla_num""")
    eligible = cursor.fetchall()
    return total, eligible[:max(0, 1000-total)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--credentials-out", type=Path)
    args = parser.parse_args()
    if args.apply:
        if not args.credentials_out:
            parser.error("Indique --credentials-out en un directorio privado")
        output = args.credentials_out.resolve()
        if output.is_relative_to(Path(__file__).resolve().parents[1]) or output.exists():
            parser.error("Use un archivo nuevo fuera del repositorio")
        if os.name == "posix" and output.parent.stat().st_mode & 0o077:
            parser.error("Se requiere un directorio privado (chmod 700)")
    settings = Settings()
    if settings.oracle_admin_user.upper() != "CARBURANTES":
        parser.error("Se requiere el propietario CARBURANTES del laboratorio")
    with oracledb.connect(user=settings.oracle_admin_user, password=settings.oracle_admin_password,
                          dsn=settings.oracle_dsn) as db:
        cursor = db.cursor()
        if args.apply:
            cursor.execute("SELECT version_num FROM web_schema_version WHERE version_num=12 FOR UPDATE")
            if not cursor.fetchone():
                parser.error("Falta la versión 012")
            cursor.execute("SELECT version_num FROM web_schema_version WHERE version_num=13")
            if not cursor.fetchone():
                parser.error("Falta la versión 013")
        total, candidates = plan(cursor)
        print(f"Cuentas existentes: {total}. Altas previstas: {len(candidates)}. Total previsto: {total+len(candidates)}.")
        if not args.apply or not candidates:
            return
        cursor.execute("SELECT id_rol FROM rol WHERE nombre='PROPIETARIO'")
        role, = cursor.fetchone()
        hasher = PasswordHash.recommended()
        account = cursor.var(oracledb.NUMBER)
        # El archivo debe quedar persistido antes del commit, incluso ante una caída del cliente.
        with os.fdopen(
                os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["usuario", "rol", "contrasena"])
            for person, ci, name in candidates:
                password = secrets.token_urlsafe(24)
                cursor.execute("""INSERT INTO usuario_sistema(usuario,nombre_completo,hash_credencial)
                    VALUES(:login,:nombre,:credencial) RETURNING id_usuario INTO :cuenta""",
                    login="siges_prop_"+ci, nombre=name[:150], credencial=hasher.hash(password), cuenta=account)
                key = int(account.getvalue()[0])
                cursor.execute("INSERT INTO usuario_rol(id_usuario,id_rol) VALUES(:cuenta,:rol)", cuenta=key, rol=role)
                cursor.execute("INSERT INTO web_usuario_persona(id_usuario,id_persona) VALUES(:cuenta,:persona)",
                               cuenta=key, persona=person)
                cursor.execute("""INSERT INTO auditoria_funcional(usuario_bd,accion,objeto,id_registro,motivo_evento)
                    VALUES(USER,'INSERT','USUARIO_SISTEMA',:registro,'SEMILLA_PROPIETARIO')""", registro=str(key))
                writer.writerow([ci, "PROPIETARIO", password])
            handle.flush()
            os.fsync(handle.fileno())
        db.commit()
        print(f"Altas confirmadas: {len(candidates)}.")


if __name__ == "__main__":
    main()
