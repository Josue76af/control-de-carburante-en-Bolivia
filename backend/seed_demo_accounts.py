"""Crea las seis cuentas de presentación en Oracle y exporta sus claves fuera del repo."""

import argparse
import csv
from pathlib import Path
import secrets

import oracledb
from pydantic_settings import BaseSettings, SettingsConfigDict
from pwdlib import PasswordHash


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    oracle_admin_user: str
    oracle_admin_password: str
    oracle_dsn: str
    demo_operator_password: str | None = None


ROLES = (
    "PROPIETARIO", "OPERADOR", "ADMIN_ESTACION", "SUPERVISOR",
    "ADMIN_CENTRAL", "AUDITOR",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--credentials-out", required=True, type=Path)
    args = parser.parse_args()
    output = args.credentials_out.resolve()
    repository = Path(__file__).resolve().parent.parent
    if output.is_relative_to(repository):
        parser.error("El archivo de credenciales debe estar fuera del repositorio")
    if output.exists():
        parser.error("El archivo de credenciales ya existe")

    settings = Settings()
    if settings.demo_operator_password and len(settings.demo_operator_password) < 20:
        parser.error("DEMO_OPERATOR_PASSWORD debe tener al menos 20 caracteres")
    credentials = []
    with oracledb.connect(
        user=settings.oracle_admin_user,
        password=settings.oracle_admin_password,
        dsn=settings.oracle_dsn,
    ) as db:
        cursor = db.cursor()
        cursor.execute("SELECT id_persona FROM persona WHERE ci='DEMO-1001'")
        person = cursor.fetchone()
        cursor.execute("SELECT id_estacion FROM estacion_servicio WHERE codigo='DEMO-ES-01'")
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
            password = (settings.demo_operator_password if role == "OPERADOR"
                        and settings.demo_operator_password else secrets.token_urlsafe(24))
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
                   SELECT :uid,id_rol FROM rol WHERE nombre=:role""",
                uid=uid, role=role,
            )
            if role == "PROPIETARIO":
                cursor.execute(
                    "INSERT INTO web_usuario_persona(id_usuario,id_persona) VALUES(:uid,:pid)",
                    uid=uid, pid=person[0],
                )
            if role in ("OPERADOR", "ADMIN_ESTACION"):
                cursor.execute(
                    """INSERT INTO asignacion_estacion(id_usuario,id_estacion,fecha_inicio)
                       VALUES(:uid,:station,TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE)))""",
                    uid=uid, station=station[0],
                )
            credentials.append((username, role, password))

        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("usuario", "rol", "contrasena"))
            writer.writerows(credentials)
        db.commit()
    print(f"Creadas {len(credentials)} cuentas. Credenciales en {output}")


if __name__ == "__main__":
    main()
