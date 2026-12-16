"""Crea una cuenta web con contraseña ingresada de forma privada."""
import argparse
import getpass
from pathlib import Path

import oracledb
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from pwdlib import PasswordHash


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parent.parent / ".env",
                                      extra="ignore", hide_input_in_errors=True)
    oracle_admin_user: str
    oracle_admin_password: str = Field(repr=False)
    oracle_dsn: str


parser = argparse.ArgumentParser()
parser.add_argument("usuario")
parser.add_argument("nombre")
parser.add_argument("rol", choices=["PROPIETARIO", "OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR"])
parser.add_argument("--persona", type=int)
parser.add_argument("--correo", help="Dirección para la recuperación de la cuenta.")
args = parser.parse_args()
if (args.rol == "PROPIETARIO") != (args.persona is not None):
    parser.error("El propietario requiere --persona y otros roles no lo admiten")
password = getpass.getpass("Contraseña: ")
if len(password.strip()) < 12 or len(password) > 256:
    parser.error("Se requieren de 12 a 256 caracteres")
settings = Settings()
with oracledb.connect(user=settings.oracle_admin_user, password=settings.oracle_admin_password,
                      dsn=settings.oracle_dsn) as db:
    cursor = db.cursor()
    cursor.execute("SELECT id_rol FROM rol WHERE nombre=:rol", rol=args.rol)
    role = cursor.fetchone()
    if role is None:
        parser.error("Falta el rol en Oracle. Aplique la migración 001")
    cursor.execute(
        """INSERT INTO usuario_sistema(usuario,nombre_completo,hash_credencial,correo)
           VALUES(:usuario,:nombre,:hash,:correo) RETURNING id_usuario INTO :id_usuario""",
        usuario=args.usuario.lower(), nombre=args.nombre,
        correo=args.correo,
        hash=PasswordHash.recommended().hash(password),
        id_usuario=(user_id := cursor.var(oracledb.NUMBER)),
    )
    uid = int(user_id.getvalue()[0])
    cursor.execute("INSERT INTO usuario_rol(id_usuario,id_rol) VALUES(:account_id,:rid)",
                   account_id=uid, rid=role[0])
    if args.persona is not None:
        cursor.execute(
            "INSERT INTO web_usuario_persona(id_usuario,id_persona) VALUES(:account_id,:pid)",
            account_id=uid, pid=args.persona,
        )
    db.commit()
    print(f"Cuenta creada. ID {uid}")
