from fastapi import HTTPException


# Mensajes locales. Nunca reenviar texto de Oracle, ni siquiera para errores previstos.
MESSAGES = {
    20601: "Los litros deben ser positivos y tener hasta dos decimales",
    20602: "El lote debe tener proveedor y corresponder al combustible del tanque",
    20603: "La recepción excede la capacidad del tanque",
    20604: "Se requiere administración vigente de una estación activa",
    20605: "El documento de recepción ya existe",
    20606: "Lote o tanque inexistente",
    20607: "El documento de recepción es obligatorio",
    20608: "El tanque no está activo",
    20701: "Faltan datos de persona, vehículo, manguera u operador",
    20702: "Revise los litros solicitados, los decimales y el límite autorizado",
    20703: "Código de operación inválido",
    20704: "Código de operación ya utilizado",
    20705: "Persona inactiva o bloqueada",
    20706: "El vehículo no está activo o no pertenece a la persona",
    20707: "Los litros superan la capacidad nominal del vehículo",
    20708: "Manguera/tanque/combustible incompatibles",
    20709: "Estación o equipo no disponible",
    20710: "Inventario insuficiente en tanque",
    20711: "Operador sin rol o asignación vigente a la estación",
    20712: "El número de vehículos habilitados excede lo permitido",
    20713: "Vehículo sin habilitación vigente",
    20714: "La operación contiene datos duplicados",
    20715: "Revise el registro de persona, vehículo, equipo, política y precio",
    20716: "Persona o vehículo con bloqueo vigente",
    20821: "El precio y la fecha futura de vigencia deben ser válidos",
    20822: "El nuevo precio se superpone con el último período registrado",
    20823: "Combustible activo no encontrado",
    20824: "La política requiere valores válidos y una vigencia futura",
    20825: "La nueva política se superpone con la última vigencia",
}


def business_error(error, group, statuses):
    code = getattr(error.args[0], "code", None)
    if code not in MESSAGES or code // 100 != group:
        raise error
    return HTTPException(statuses.get(code, 422), MESSAGES[code])
