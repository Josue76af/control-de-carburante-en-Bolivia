"""Contratos estáticos del diagnóstico. No abren sesiones ni ejecutan SQL."""
import re
from pathlib import Path

import pytest


DATABASE = Path(__file__).resolve().parents[2] / "database"


def sql(path):
    source = (DATABASE / path).read_text(encoding="utf-8")
    return " ".join(re.sub(r"--.*", "", source).upper().split())


@pytest.mark.parametrize("kind", ["TAB", "COL"])
def test_oracle_26ai_privilege_columns(kind):
    api = sql("seguridad/04_verificacion_api.sql")
    dba = sql("seguridad/02_usuarios_roles_privilegios.sql")
    assert f"FROM ALL_{kind}_PRIVS WHERE TABLE_SCHEMA='CARBURANTES'" in api
    assert (f"FROM DBA_{kind}_PRIVS WHERE GRANTEE IN (SELECT NOMBRE FROM ALCANCE) "
            "AND (OWNER='CARBURANTES'") in dba


def test_database_version_independent_of_product_name():
    query = sql("seguridad/01_diagnostico.sql")
    assert "FROM PRODUCT_COMPONENT_VERSION WHERE VERSION_FULL IS NOT NULL;" in query


def test_grants_do_not_register_a_schema_version():
    grants = sql("app_migrations/003_api_grants.sql")
    assert "GRANT CREATE SESSION TO CARBURANTES_API" in grants
    assert all(s.strip().startswith("GRANT ") for s in grants.split(";") if s.strip())


def test_trigger_policy_matches_migration_005():
    migration = sql("app_migrations/005_integridad_operativa.sql")
    check = sql("seguridad/03_integridad_objetos.sql")
    assert "ALTER TRIGGER TRG_VEHICULO_MAX_DOS DISABLE" in migration
    assert "CREATE OR REPLACE TRIGGER TRG_HABILITACION_LIMITE" in migration
    assert "'TRG_VEHICULO_MAX_DOS','DISABLED'" in check
    assert "'TRG_HABILITACION_LIMITE','ENABLED'" in check
    assert "T.STATUS=P.ESTADO AND O.STATUS='VALID'" in check
