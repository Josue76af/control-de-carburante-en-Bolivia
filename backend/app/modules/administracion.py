from datetime import date, datetime, time
from decimal import Decimal
import re
from typing import Literal

import oracledb
from fastapi import APIRouter, HTTPException, Request

from app.core.access import require_roles
from app.database.oracle import connection, rows
from app.modules.consultas import User
from app.modules.operaciones import Form, change
from pydantic import Field

router = APIRouter(prefix="/administracion", tags=["Administración nacional"])
Department = Literal["Chuquisaca","La Paz","Cochabamba","Oruro","Potosí","Tarija","Santa Cruz","Beni","Pando"]


class Station(Form):
    codigo: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9-]+$")
    nombre: str = Field(min_length=3, max_length=100)
    departamento: Department
    municipio: str = Field(min_length=2, max_length=80)
    direccion: str | None = Field(None, max_length=250)
    latitud: Decimal = Field(ge=-90, le=90, decimal_places=7)
    longitud: Decimal = Field(ge=-180, le=180, decimal_places=7)
    estado: Literal["ACTIVA","INACTIVA","MANTENIMIENTO","SUSPENDIDA","BLOQUEADA"]
    responsable: str | None = Field(None, max_length=150)
    horario: str | None = Field(None, max_length=100)
    telefono: str | None = Field(None, max_length=25)
    correo: str | None = Field(None, max_length=254)


class Price(Form):
    id_combustible: int = Field(gt=0)
    tarifa: Literal["SUBVENCIONADO", "INTERNACIONAL"]
    precio_litro: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    vigencia_desde: date


class Policy(Form):
    litros_semanales: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    max_vehiculos: int = Field(ge=1, le=999)
    vigencia_desde: date
    motivo: str = Field(min_length=5, max_length=250)


@router.get("/catalogos")
def catalogs(user: User):
    require_roles(user, "ADMIN_CENTRAL")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute("SELECT id_combustible,nombre FROM tipo_combustible WHERE estado='A' ORDER BY nombre")
        fuels = rows(cursor)
        cursor.execute("""
            SELECT id_politica,litros_semanales,max_vehiculos,vigencia_desde,vigencia_hasta,motivo
              FROM politica_subvencion ORDER BY vigencia_desde DESC FETCH FIRST 30 ROWS ONLY
        """)
        policies = rows(cursor)
        cursor.execute("""
            SELECT f.nombre AS combustible,p.tarifa,p.precio_litro,p.vigencia_desde,p.vigencia_hasta
              FROM precio_combustible p JOIN tipo_combustible f ON f.id_combustible=p.id_combustible
             ORDER BY p.vigencia_desde DESC,p.id_precio DESC FETCH FIRST 80 ROWS ONLY
        """)
        return {"combustibles": fuels, "politicas": policies, "precios": rows(cursor)}


def call_catalog(cursor, procedure, values):
    try:
        cursor.callproc(procedure, values)
    except oracledb.DatabaseError as error:
        match = re.search(r"ORA-208(2[1-5]): ([^\n]+)", str(error))
        if not match:
            raise
        status = {"22": 409, "23": 404, "25": 409}.get(match.group(1), 422)
        raise HTTPException(status, match.group(2)) from None


@router.post("/precios", status_code=201)
def add_price(body: Price, request: Request, user: User):
    require_roles(user, "ADMIN_CENTRAL")
    with connection() as db:
        cursor = db.cursor()
        call_catalog(cursor, "PRC_SIGES_PRECIO", [
            body.id_combustible, body.tarifa, body.precio_litro, datetime.combine(body.vigencia_desde, time.min),
        ])
        change(cursor, request, user, "INSERT", "PRECIO_COMBUSTIBLE",
               f"{body.id_combustible}/{body.tarifa}/{body.vigencia_desde}", updated=body.model_dump(mode="json"))
        db.commit()
        return {"estado": "vigencia registrada"}


@router.post("/politicas", status_code=201)
def add_policy(body: Policy, request: Request, user: User):
    require_roles(user, "ADMIN_CENTRAL")
    with connection() as db:
        cursor = db.cursor()
        call_catalog(cursor, "PRC_SIGES_POLITICA", [
            body.litros_semanales, body.max_vehiculos, datetime.combine(body.vigencia_desde, time.min), body.motivo,
        ])
        change(cursor, request, user, "INSERT", "POLITICA_SUBVENCION", body.vigencia_desde,
               updated=body.model_dump(mode="json"), reason="NUEVA_VIGENCIA")
        db.commit()
        return {"estado": "vigencia registrada"}


@router.get("/estaciones/{codigo}")
def station_detail(codigo: str, user: User):
    require_roles(user, "ADMIN_CENTRAL")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute("""
            SELECT codigo,nombre,departamento,municipio,direccion,latitud,longitud,estado,responsable,horario,telefono,correo
              FROM estacion_servicio WHERE codigo=UPPER(:codigo)
        """, codigo=codigo.strip())
        data = rows(cursor)
        if not data:
            raise HTTPException(404, "Estación no encontrada")
        return data[0]


@router.post("/estaciones", status_code=201)
def add_station(body: Station, request: Request, user: User):
    require_roles(user, "ADMIN_CENTRAL")
    with connection() as db:
        cursor = db.cursor()
        values = body.model_dump()
        values["codigo"] = body.codigo.upper()
        try:
            cursor.execute("""
                INSERT INTO estacion_servicio(codigo,nombre,departamento,municipio,direccion,latitud,longitud,
                                              estado,responsable,horario,telefono,correo)
                VALUES (:codigo,:nombre,:departamento,:municipio,:direccion,:latitud,:longitud,
                        :estado,:responsable,:horario,:telefono,:correo)
            """, values)
        except oracledb.IntegrityError as error:
            if error.args[0].code != 1:
                raise
            raise HTTPException(409, "Ya existe una estación con ese código") from None
        change(cursor, request, user, "INSERT", "ESTACION_SERVICIO", values["codigo"],
               updated={"nombre": body.nombre, "estado": body.estado, "departamento": body.departamento})
        db.commit()
        return {"codigo": values["codigo"]}


@router.post("/estaciones/{codigo}")
def update_station(codigo: str, body: Station, request: Request, user: User):
    require_roles(user, "ADMIN_CENTRAL")
    if codigo.upper() != body.codigo.upper():
        raise HTTPException(409, "El código de estación es estable")
    with connection() as db:
        cursor = db.cursor()
        values = body.model_dump()
        values["codigo"] = codigo.upper()
        cursor.execute("""
            SELECT id_tanque FROM tanque_estacion WHERE id_estacion=(
                SELECT id_estacion FROM estacion_servicio WHERE codigo=:codigo
            ) ORDER BY id_tanque FOR UPDATE
        """, codigo=values["codigo"])
        cursor.fetchall()
        cursor.execute("""
            SELECT nombre,departamento,estado FROM estacion_servicio WHERE codigo=:codigo FOR UPDATE
        """, codigo=values["codigo"])
        before = rows(cursor)
        if not before:
            raise HTTPException(404, "Estación no encontrada")
        cursor.execute("""
            UPDATE estacion_servicio SET nombre=:nombre,departamento=:departamento,municipio=:municipio,
                direccion=:direccion,latitud=:latitud,longitud=:longitud,estado=:estado,
                responsable=:responsable,horario=:horario,telefono=:telefono,correo=:correo
             WHERE codigo=:codigo
        """, values)
        change(cursor, request, user, "UPDATE", "ESTACION_SERVICIO", values["codigo"], previous=before[0],
               updated={"nombre": body.nombre, "estado": body.estado, "departamento": body.departamento})
        db.commit()
        return {"codigo": values["codigo"]}
