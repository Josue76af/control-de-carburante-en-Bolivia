"""Crea las seis cuentas de presentación en Oracle y exporta sus claves fuera del repo."""

import argparse
import csv
from pathlib import Path
import secrets

import oracledb
from pydantic_settings import BaseSettings, SettingsConfigDict
from pwdlib import PasswordHash


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parent.parent / ".env", extra="ignore")
    oracle_admin_user: str
    oracle_admin_password: str
    oracle_dsn: str


ROLES = (
    "PROPIETARIO", "OPERADOR", "ADMIN_ESTACION", "SUPERVISOR",
    "ADMIN_CENTRAL", "AUDITOR",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--credentials-out", required=True, type=Path)
    parser.add_argument("--legacy", action="store_true", help="Usa las semillas históricas de los módulos 01/02.")
    args = parser.parse_args()
    output = args.credentials_out.resolve()
    repository = Path(__file__).resolve().parent.parent
    if output.is_relative_to(repository):
        parser.error("El archivo de credenciales debe estar fuera del repositorio")
    if output.exists():
        parser.error("El archivo de credenciales ya existe")

    settings = Settings()
    credentials = []
    with oracledb.connect(
        user=settings.oracle_admin_user,
        password=settings.oracle_admin_password,
        dsn=settings.oracle_dsn,
    ) as db:
        cursor = db.cursor()
        ci = "DEMO-1001" if args.legacy else "00000001"
        station_code = "DEMO-ES-01" if args.legacy else "DEMO-SIG-01"
        if not args.legacy:
            cursor.execute("SELECT COUNT(*) FROM persona WHERE semilla_num IS NULL")
            if cursor.fetchone()[0]:
                parser.error("Se requiere un esquema Oracle de demostración aislado")
            cursor.execute("SELECT COUNT(*) FROM estacion_servicio WHERE semilla_num IS NULL")
            if cursor.fetchone()[0]:
                parser.error("Se requiere un esquema Oracle de demostración aislado")
        cursor.execute("SELECT id_persona FROM persona WHERE ci=:ci", ci=ci)
        person = cursor.fetchone()
        cursor.execute("SELECT id_estacion FROM estacion_servicio WHERE codigo=:codigo", codigo=station_code)
        station = cursor.fetchone()
        if not person or not station:
            parser.error("Cargue los datos demo de los módulos 01 y 02 primero")
        cursor.execute("SELECT nombre FROM rol")
        available_roles = {row[0] for row in cursor}
        missing_roles = set(ROLES) - available_roles
        if missing_roles:
            parser.error(f"Faltan roles en Oracle: {', '.join(sorted(missing_roles))}")

        for role in ROLES:
            username = f"web_demo_{role.lower()}"
            cursor.execute("SELECT 1 FROM usuario_sistema WHERE usuario=:username", username=username)
            if cursor.fetchone():
                parser.error(f"La cuenta {username} ya existe. No se cambiaron contraseñas")

        for role in ROLES:
            username = f"web_demo_{role.lower()}"
            password = secrets.token_urlsafe(24)
            user_id = cursor.var(oracledb.NUMBER)
            cursor.execute(
                """INSERT INTO usuario_sistema(usuario,nombre_completo,hash_credencial)
                   VALUES(:username,:name,:hash) RETURNING id_usuario INTO :user_id""",
                username=username, name=f"Demostración {role.replace('_', ' ').title()}",
                hash=PasswordHash.recommended().hash(password), user_id=user_id,
            )
            uid = int(user_id.getvalue()[0])
            cursor.execute(
                """INSERT INTO usuario_rol(id_usuario,id_rol)
                   SELECT :account_id,id_rol FROM rol WHERE nombre=:role""",
                account_id=uid, role=role,
            )
            if role == "PROPIETARIO":
                cursor.execute(
                    "INSERT INTO web_usuario_persona(id_usuario,id_persona) VALUES(:account_id,:pid)",
                    account_id=uid, pid=person[0],
                )
            if role in ("OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "AUDITOR"):
                cursor.execute(
                    """INSERT INTO asignacion_estacion(id_usuario,id_estacion,fecha_inicio)
                       VALUES(:account_id,:station,TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE)))""",
                    account_id=uid, station=station[0],
                )
            credentials.append((ci if role == "PROPIETARIO" else username, role, password))

        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("usuario", "rol", "contrasena"))
            writer.writerows(credentials)
        db.commit()
    print(f"Creadas {len(credentials)} cuentas. Credenciales en {output}")


if __name__ == "__main__":
    main()
