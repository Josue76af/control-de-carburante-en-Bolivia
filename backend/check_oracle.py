"""Diagnóstico de solo lectura del esquema Oracle. Ejecutar tras activar el túnel."""

from pathlib import Path
import re

import oracledb
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parent.parent / ".env", extra="ignore")
    oracle_admin_user: str = "CARBURANTES"
    oracle_admin_password: str = ""
    oracle_dsn: str


settings = Settings()
if not settings.oracle_admin_password:
    raise SystemExit("Complete ORACLE_ADMIN_PASSWORD en .env antes de comprobar Oracle")

database_dir = Path(__file__).resolve().parent.parent / "database"
expected = set()
for script in database_dir.glob("modulo_*/**/*.sql"):
    content = script.read_text(encoding="utf-8-sig")
    expected.update(re.findall(r"\bCREATE\s+TABLE\s+([A-Z][A-Z0-9_]*)", content, re.I))
expected = {name.upper() for name in expected}

with oracledb.connect(
    user=settings.oracle_admin_user,
    password=settings.oracle_admin_password,
    dsn=settings.oracle_dsn,
) as db:
    cursor = db.cursor()
    cursor.execute("SELECT table_name FROM user_tables")
    installed = {row[0] for row in cursor}
    cursor.execute(
        """SELECT object_name, object_type FROM user_objects
           WHERE status='INVALID' ORDER BY object_type,object_name"""
    )
    invalid = cursor.fetchall()
    print(f"Tablas originales detectadas en scripts: {len(expected)}")
    print(f"Tablas originales instaladas: {len(expected & installed)}")
    print(f"Faltantes: {', '.join(sorted(expected - installed)) or 'ninguna'}")
    print(f"Objetos inválidos: {len(invalid)}")
    for name, kind in invalid:
        print(f"  {kind}: {name}")
    for table in ("PERSONA", "VEHICULO", "ESTACION_SERVICIO", "CARGA_COMBUSTIBLE"):
        if table in installed:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            print(f"{table}: {cursor.fetchone()[0]}")
