from hashlib import sha256
import logging
from email.message import EmailMessage
import secrets
import smtplib
import ssl
from urllib.parse import urlsplit

import oracledb
from fastapi import APIRouter, BackgroundTasks, Cookie, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.core.settings import settings
from app.database.oracle import connection

router = APIRouter(tags=["Autenticación"])
ROLES = frozenset({"PROPIETARIO", "OPERADOR", "ADMIN_ESTACION", "SUPERVISOR", "ADMIN_CENTRAL", "AUDITOR"})
SESSION_AGE = 8 * 3600
password_hash = PasswordHash.recommended()
dummy_hash = password_hash.hash(secrets.token_urlsafe(32))
logger = logging.getLogger(__name__)


class Account(BaseModel):
    usuario: str = Field(min_length=1, max_length=60)


class LoginRequest(Account):
    clave: str = Field(min_length=1, max_length=256)


class ResetRequest(BaseModel):
    token: str = Field(min_length=40, max_length=100)
    clave: str = Field(min_length=12, max_length=256)

    @field_validator("clave")
    @classmethod
    def minimum_length(cls, value):
        if len(value.strip()) < 12:
            raise ValueError("Contraseña demasiado corta")
        return value


def digest(value):
    return sha256(value.encode()).hexdigest()


def request_ip(request):
    return request.client.host[:64] if request.client else None


def audit_access(cursor, request, action, user_id=None, role=None, reason=None):
    cursor.execute("""
        INSERT INTO auditoria_funcional
         (id_usuario, usuario_bd, accion, objeto, id_registro, rol_aplicacion, ip_origen, motivo_evento)
        VALUES (:usuario, USER, :accion, 'USUARIO_SISTEMA', :registro, :rol, :ip, :motivo)
    """, usuario=user_id, accion=action, registro=str(user_id) if user_id else None,
        rol=role, ip=request_ip(request), motivo=reason)


def consume_attempt(cursor, key, limit):
    try:
        cursor.execute("INSERT INTO web_intento_acceso (clave) VALUES (:clave)", clave=key)
    except oracledb.IntegrityError as error:
        if error.args[0].code != 1:
            raise
    cursor.execute("""
        SELECT intentos, CASE WHEN vence_en > SYSTIMESTAMP THEN 1 ELSE 0 END
          FROM web_intento_acceso WHERE clave=:clave FOR UPDATE
    """, clave=key)
    attempts, active = cursor.fetchone()
    if active and attempts >= limit:
        raise HTTPException(429, "Demasiados intentos. Espere cinco minutos.")
    cursor.execute("""
        UPDATE web_intento_acceso
           SET intentos=CASE WHEN vence_en>SYSTIMESTAMP THEN intentos+1 ELSE 1 END,
               vence_en=CASE WHEN vence_en>SYSTIMESTAMP THEN vence_en
                             ELSE SYSTIMESTAMP + INTERVAL '5' MINUTE END
         WHERE clave=:clave
    """, clave=key)


def find_account(cursor, username):
    cursor.execute("""
        SELECT u.id_usuario, u.hash_credencial, r.nombre, COALESCE(u.correo, p.correo)
          FROM usuario_sistema u
          JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
          JOIN rol r ON r.id_rol=ur.id_rol
          LEFT JOIN web_usuario_persona w ON w.id_usuario=u.id_usuario
          LEFT JOIN persona p ON p.id_persona=w.id_persona
         WHERE u.estado='ACTIVO'
           AND ((r.nombre='PROPIETARIO' AND lower(p.ci)=:usuario AND p.estado='ACTIVO')
                  OR (r.nombre<>'PROPIETARIO' AND lower(u.usuario)=:usuario))
         FETCH FIRST 2 ROWS ONLY
    """, usuario=username)
    matches = cursor.fetchall()
    return matches[0] if len(matches) == 1 and matches[0][2] in ROLES else None


def current_user(session: str | None = Cookie(default=None)):
    if not session or not 40 <= len(session) <= 100:
        raise HTTPException(401, "Inicie sesión")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute("""
            SELECT u.id_usuario, u.usuario, u.nombre_completo, r.nombre, w.id_persona
              FROM web_sesion s JOIN usuario_sistema u ON u.id_usuario=s.id_usuario
              JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
              JOIN rol r ON r.id_rol=ur.id_rol
              LEFT JOIN web_usuario_persona w ON w.id_usuario=u.id_usuario
              LEFT JOIN persona p ON p.id_persona=w.id_persona
             WHERE s.token_hash=:token AND s.revocada_en IS NULL AND s.vence_en>SYSTIMESTAMP
               AND u.estado='ACTIVO'
               AND (r.nombre<>'PROPIETARIO' OR p.estado='ACTIVO')
        """, token=digest(session))
        results = cursor.fetchall()
    if len(results) != 1 or results[0][3] not in ROLES:
        raise HTTPException(401, "Sesión vencida o cuenta inactiva")
    user_id, username, name, role, person_id = results[0]
    return {"id_usuario": user_id, "usuario": username, "nombre_completo": name,
            "roles": [role], "id_persona": person_id}


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response):
    username = body.usuario.strip().lower()
    key = digest("login:account:" + username)
    token = secrets.token_urlsafe(36)
    with connection() as db:
        cursor = db.cursor()
        consume_attempt(cursor, digest("login:ip:" + (request_ip(request) or "")), 40)
        consume_attempt(cursor, key, 5)
        account = find_account(cursor, username)
        stored = account[1] if account and account[1] and account[1].startswith("$argon2") else dummy_hash
        try:
            valid = password_hash.verify(body.clave, stored) and stored != dummy_hash
        except (UnknownHashError, ValueError):
            valid = False
        if not valid:
            audit_access(cursor, request, "LOGIN", reason="CREDENCIALES_INVALIDAS")
            db.commit()
            raise HTTPException(401, "Credenciales inválidas")
        cursor.execute("SELECT estado FROM usuario_sistema WHERE id_usuario=:id FOR UPDATE", id=account[0])
        if cursor.fetchone()[0] != "ACTIVO":
            raise HTTPException(401, "Credenciales inválidas")
        fresh = find_account(cursor, username)
        if fresh != account:
            raise HTTPException(401, "Credenciales inválidas")
        cursor.execute("""
            INSERT INTO web_sesion (token_hash, id_usuario, vence_en)
            VALUES (:token, :usuario, SYSTIMESTAMP + INTERVAL '8' HOUR)
        """, token=digest(token), usuario=account[0])
        if (previous := request.cookies.get("session")) and 40 <= len(previous) <= 100:
            cursor.execute("""
                UPDATE web_sesion SET revocada_en=SYSTIMESTAMP
                 WHERE token_hash=:token AND revocada_en IS NULL AND id_usuario=:id
            """, token=digest(previous), id=account[0])
        cursor.execute("DELETE FROM web_intento_acceso WHERE clave=:clave", clave=key)
        audit_access(cursor, request, "LOGIN", account[0], account[2])
        db.commit()
    response.set_cookie("session", token, max_age=SESSION_AGE, httponly=True,
                        secure=settings.secure_cookies, samesite="lax")
    return {"estado": "autenticado"}


@router.post("/logout")
def logout(request: Request, response: Response, session: str | None = Cookie(default=None)):
    if session and 40 <= len(session) <= 100:
        try:
            user = current_user(session)
        except HTTPException as error:
            if error.status_code != 401:
                raise
        else:
            with connection() as db:
                cursor = db.cursor()
                cursor.execute("""
                    UPDATE web_sesion SET revocada_en=SYSTIMESTAMP
                     WHERE token_hash=:token AND revocada_en IS NULL
                """, token=digest(session))
                if cursor.rowcount:
                    audit_access(cursor, request, "LOGOUT", user["id_usuario"], user["roles"][0])
                db.commit()
    response.delete_cookie("session", secure=settings.secure_cookies, httponly=True, samesite="lax")
    return {"estado": "sesión cerrada"}


def send_recovery(email, token):
    try:
        message = EmailMessage()
        message["From"] = settings.smtp_sender
        message["To"] = email
        message["Subject"] = "Restablecer contraseña de SIGES-BO"
        origin = settings.allowed_origin.rstrip("/")
        link = f"{origin}/restablecer#token={token}"
        message.set_content(
            f"Abre este enlace en los próximos 15 minutos para cambiar tu contraseña.\n{link}\n"
            "Si no solicitaste el cambio, ignora este mensaje."
        )
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port,
                              context=ssl.create_default_context(), timeout=8) as smtp:
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, ValueError):
        logger.error("No se pudo entregar el correo de recuperación")


@router.post("/auth/recuperacion", status_code=202)
def recovery(body: Account, request: Request, tasks: BackgroundTasks):
    if not settings.smtp_host or not settings.smtp_sender or urlsplit(settings.allowed_origin).scheme != "https":
        raise HTTPException(503, "La recuperación por correo no está habilitada.")
    username = body.usuario.strip().lower()
    with connection() as db:
        cursor = db.cursor()
        consume_attempt(cursor, digest("recovery:ip:" + (request_ip(request) or "")), 15)
        consume_attempt(cursor, digest("recovery:account:" + username), 3)
        account = find_account(cursor, username)
        if account and account[3]:
            token = secrets.token_urlsafe(36)
            cursor.execute("SELECT id_usuario FROM usuario_sistema WHERE id_usuario=:id FOR UPDATE", id=account[0])
            if find_account(cursor, username) != account:
                db.commit()
                return {"estado": "solicitud recibida"}
            cursor.execute("DELETE FROM web_recuperacion WHERE id_usuario=:id", id=account[0])
            cursor.execute("""
                INSERT INTO web_recuperacion (token_hash, id_usuario, vence_en)
                VALUES (:token, :id, SYSTIMESTAMP + INTERVAL '15' MINUTE)
            """, token=digest(token), id=account[0])
            tasks.add_task(send_recovery, account[3], token)
        db.commit()
    return {"estado": "solicitud recibida"}


@router.post("/auth/restablecer")
def reset_password(body: ResetRequest, request: Request):
    with connection() as db:
        cursor = db.cursor()
        consume_attempt(cursor, digest("reset:ip:" + (request_ip(request) or "")), 15)
        token = digest(body.token)
        cursor.execute("SELECT id_usuario FROM web_recuperacion WHERE token_hash=:token", token=token)
        account = cursor.fetchone()
        if account:
            cursor.execute("SELECT estado FROM usuario_sistema WHERE id_usuario=:id FOR UPDATE", id=account[0])
            if cursor.fetchone()[0] == "ACTIVO":
                cursor.execute("""
                    DELETE FROM web_recuperacion WHERE token_hash=:token AND vence_en>SYSTIMESTAMP
                """, token=token)
                if cursor.rowcount:
                    cursor.execute("UPDATE usuario_sistema SET hash_credencial=:clave WHERE id_usuario=:id",
                                   clave=password_hash.hash(body.clave), id=account[0])
                    cursor.execute("""
                        UPDATE web_sesion SET revocada_en=SYSTIMESTAMP
                         WHERE id_usuario=:id AND revocada_en IS NULL
                    """, id=account[0])
                    audit_access(cursor, request, "UPDATE", account[0], reason="RECUPERACION_CREDENCIAL")
                    db.commit()
                    return {"estado": "contraseña actualizada"}
        db.commit()
    raise HTTPException(400, "El enlace es inválido o ha vencido.")
