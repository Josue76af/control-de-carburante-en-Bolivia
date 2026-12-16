from typing import Annotated, Literal

import oracledb
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, SecretStr, field_validator, model_validator

from app.core.access import LOCAL_TODAY, require_roles
from app.database.oracle import connection, rows
from app.modules.auth import digest, password_hash, request_ip
from app.modules.consultas import Page, User, page_result
from app.modules.operaciones import Form


def central(user: User):
    require_roles(user, "ADMIN_CENTRAL")


router = APIRouter(prefix="/administracion/gestion", dependencies=[Depends(central)])
Role = Literal["ADMIN_CENTRAL", "PROPIETARIO", "OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "AUDITOR"]
State = Literal["ACTIVO", "INACTIVO", "BLOQUEADO"]
CI = Annotated[str, Field(pattern=r"^[0-9]{8}$")]


class Contact(Form):
    correo: str | None = Field(None, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class Person(Contact):
    nombres: str = Field(min_length=1, max_length=100)
    apellidos: str = Field(min_length=1, max_length=120)
    telefono: str | None = Field(None, pattern=r"^(?:\+591)?[0-9]{8}$")


class NewPerson(Person):
    ci: CI


class Account(Contact):
    nombre_completo: str = Field(min_length=2, max_length=150)


class Credential(Form):
    clave: SecretStr

    @field_validator("clave")
    @classmethod
    def secure(cls, value):
        password = value.get_secret_value()
        if not 12 <= len(password.strip()) <= 256 or len(password) > 256:
            raise ValueError("La clave debe tener de 12 a 256 caracteres")
        return value


class NewAccount(Account, Credential):
    usuario: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_.-]{2,59}$")
    rol: Role
    ci: CI | None = None
    id_estacion: int | None = Field(None, gt=0)

    @model_validator(mode="after")
    def validate_scope(self):
        if (self.rol == "PROPIETARIO") != bool(self.ci):
            raise ValueError("Revise el CI del propietario")
        if (self.rol not in ("ADMIN_CENTRAL", "PROPIETARIO")) != bool(self.id_estacion):
            raise ValueError("Revise la estación asignada")
        return self


class Status(Form):
    estado: State


PERSON = "p.id_persona,p.ci,p.nombres,p.apellidos,p.telefono,p.correo,p.estado,p.fecha_registro"
ACCOUNT = """usuario_sistema u LEFT JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
    LEFT JOIN rol r ON r.id_rol=ur.id_rol LEFT JOIN web_usuario_persona w ON w.id_usuario=u.id_usuario
    LEFT JOIN persona p ON p.id_persona=w.id_persona"""


@router.get("/propietarios")
def owners(pagination: Page, estado: State | None = None):
    with connection() as db:
        return page_result(db.cursor(), PERSON, "persona p",
            """(:estado IS NULL OR p.estado=:estado) AND (:busqueda IS NULL OR
            INSTR(LOWER(p.ci||' '||p.nombres||' '||p.apellidos),:busqueda)>0)""",
            "p.id_persona DESC", {"estado": estado}, pagination)


@router.get("/propietarios/{key}")
def owner(key: int):
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"SELECT {PERSON} FROM persona p WHERE p.id_persona=:id", id=key)
        people = rows(cursor)
        if not people:
            raise HTTPException(404, "Propietario inexistente")
        cursor.execute("""SELECT v.placa,v.marca,v.modelo,v.estado,f.nombre combustible,v.cilindrada_cc
            FROM vehiculo v JOIN tipo_combustible f ON f.id_combustible=v.id_combustible
            WHERE v.id_persona=:id ORDER BY v.placa""", id=key)
        return {**people[0], "vehiculos": rows(cursor)}


@router.get("/usuarios")
def accounts(pagination: Page, estado: State | None = None, rol: Role | None = None):
    with connection() as db:
        return page_result(db.cursor(), """u.id_usuario,u.usuario,u.nombre_completo,u.correo,u.estado,
            u.fecha_registro,r.nombre rol,p.ci,
            CASE WHEN u.hash_credencial LIKE '$argon2%' AND r.nombre IS NOT NULL THEN 1 ELSE 0 END editable""",
            ACCOUNT, """(:estado IS NULL OR u.estado=:estado) AND (:rol IS NULL OR r.nombre=:rol)
            AND (:busqueda IS NULL OR INSTR(LOWER(u.usuario||' '||u.nombre_completo||' '||p.ci),:busqueda)>0)""",
            "u.id_usuario DESC", {"estado": estado, "rol": rol}, pagination)


@router.get("/usuarios/{key}/estaciones")
def assignments(key: int):
    with connection() as db:
        cursor = db.cursor()
        cursor.execute(f"""SELECT e.nombre,e.codigo FROM asignacion_estacion a
            JOIN estacion_servicio e ON e.id_estacion=a.id_estacion
            WHERE a.id_usuario=:id AND a.fecha_inicio<={LOCAL_TODAY}
            AND (a.fecha_fin IS NULL OR a.fecha_fin>{LOCAL_TODAY}) ORDER BY e.nombre""", id=key)
        return rows(cursor)


ERRORS = {
    20901: (403, "La sesión administrativa ya no está vigente."),
    20902: (422, "Revise los datos de la cuenta y su perfil."),
    20903: (409, "Ya existe un registro con ese CI."),
    20904: (409, "El nombre de usuario ya está en uso."),
    20905: (409, "El propietario ya tiene una cuenta vinculada."),
    20906: (409, "Debe quedar al menos un administrador central activo."),
    20907: (404, "Compruebe que la cuenta sea editable y que el propietario o la estación estén activos."),
}


def save(request, action, body, key=None):
    fields = body.model_dump(exclude={"clave"})
    hashed = password_hash.hash(body.clave.get_secret_value()) if isinstance(body, Credential) else None
    with connection() as db:
        cursor = db.cursor()
        result = cursor.var(oracledb.NUMBER)
        try:
            cursor.callproc("prc_siges_gestion", [
                digest(request.cookies["session"]), action, key,
                fields.get("nombres") or fields.get("nombre_completo"), fields.get("apellidos"),
                fields.get("telefono"), fields.get("correo"), fields.get("ci"),
                fields.get("usuario", "").lower(), fields.get("rol"), fields.get("id_estacion"),
                hashed, fields.get("estado"), request_ip(request), result,
            ])
            record = int(result.getvalue())
            db.commit()
        except oracledb.DatabaseError as error:
            issue = ERRORS.get(error.args[0].code)
            if issue:
                raise HTTPException(*issue) from None
            raise
    return {"id": record}


@router.post("/propietarios", status_code=201)
def create_owner(request: Request, body: NewPerson):
    return save(request, "ALTA_PERSONA", body)


@router.post("/propietarios/{key}")
def edit_owner(key: int, request: Request, body: Person):
    return save(request, "EDITAR_PERSONA", body, key)


@router.post("/usuarios", status_code=201)
def create_account(request: Request, body: NewAccount):
    return save(request, "CREAR_CUENTA", body)


@router.post("/usuarios/{key}")
def edit_account(key: int, request: Request, body: Account):
    return save(request, "EDITAR_CUENTA", body, key)


@router.post("/usuarios/{key}/clave")
def reset(key: int, request: Request, body: Credential):
    return save(request, "CLAVE", body, key)


@router.post("/{tipo}/{key}/estado")
def status(tipo: Literal["propietarios", "usuarios"], key: int, request: Request, body: Status):
    action = "ESTADO_PERSONA" if tipo == "propietarios" else "ESTADO_CUENTA"
    return save(request, action, body, key)
