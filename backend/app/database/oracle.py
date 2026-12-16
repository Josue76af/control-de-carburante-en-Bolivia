from contextlib import contextmanager
from functools import lru_cache

import oracledb
from fastapi import HTTPException

from app.core.settings import settings


@lru_cache(maxsize=1)
def get_pool():
    if settings.oracle_user.upper() != "CARBURANTES_API" or not settings.oracle_password or not settings.oracle_dsn:
        raise HTTPException(503, "Servicio Oracle no disponible")
    return oracledb.create_pool(
        user=settings.oracle_user, password=settings.oracle_password,
        dsn=settings.oracle_dsn, min=0, max=8, increment=1,
        getmode=oracledb.POOL_GETMODE_TIMEDWAIT, wait_timeout=3000,
        tcp_connect_timeout=4, retry_count=0,
    )


@contextmanager
def connection():
    with get_pool().acquire() as db:
        db.call_timeout = 8000
        with db.cursor() as cursor:
            cursor.execute("ALTER SESSION SET CURRENT_SCHEMA = CARBURANTES")
        try:
            yield db
        finally:
            db.rollback()


def rows(cursor):
    names = [column.name.lower() for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor]
