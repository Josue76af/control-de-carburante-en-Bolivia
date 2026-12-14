from fastapi import HTTPException


LOCAL_TODAY = "TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE))"


def require_roles(user, *roles):
    if not set(roles).intersection(user["roles"]):
        raise HTTPException(403, "Sin permiso para consultar esta sección")


def owner_id(user):
    if user.get("id_persona") is None:
        raise HTTPException(403, "Cuenta sin propietario vinculado")
    return user["id_persona"]


def station_scope(user, station_column):
    """station_column must be a literal SQL column from a repository."""
    if "ADMIN_CENTRAL" in user["roles"]:
        return "1=1", {}
    return f"""EXISTS (
        SELECT 1 FROM asignacion_estacion aa
         WHERE aa.id_usuario=:alcance_usuario AND aa.id_estacion={station_column}
           AND aa.fecha_inicio<={LOCAL_TODAY}
           AND (aa.fecha_fin IS NULL OR aa.fecha_fin>{LOCAL_TODAY})
    )""", {"alcance_usuario": user["id_usuario"]}


def operation_scope(user):
    role = user["roles"][0]
    if role == "PROPIETARIO":
        return "s.id_persona=:alcance_persona", {"alcance_persona": owner_id(user)}
    if role == "OPERADOR":
        stations, params = station_scope(user, "s.id_estacion")
        return f"s.id_operador=:id_operador AND {stations}", {**params, "id_operador": user["id_usuario"]}
    return station_scope(user, "s.id_estacion")
