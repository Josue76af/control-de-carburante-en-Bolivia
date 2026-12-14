from typing import Annotated

from fastapi import APIRouter, Query
from app.core.access import operation_scope, station_scope, owner_id
from app.database.oracle import connection, rows
from app.modules.consultas import User

router = APIRouter(tags=["Búsqueda"])


def vehicle_scope(user):
    role=user["roles"][0]
    if role == "PROPIETARIO":
        vehicle, args = "p.id_persona=:titular", {"titular":owner_id(user)}
    elif role == "ADMIN_CENTRAL":
        vehicle, args = "1=1", {}
    elif role == "OPERADOR":
        station, params = station_scope(user,"e.id_estacion")
        vehicle, args = f"v.semilla_num IS NOT NULL AND p.semilla_num IS NOT NULL AND EXISTS (SELECT 1 FROM estacion_servicio e WHERE e.semilla_num IS NOT NULL AND e.estado='ACTIVA' AND {station})", params
    else:
        op, args = operation_scope(user)
        vehicle, args = f"EXISTS (SELECT 1 FROM solicitud_carga s WHERE s.id_vehiculo=v.id_vehiculo AND {op})", args
    return vehicle,args


@router.get("/propietarios/{persona}/ficha")
def ficha(persona:int,user:User):
    scope, binds=vehicle_scope(user)
    with connection() as db:
        cursor=db.cursor()
        cursor.execute(f"""SELECT v.placa,p.nombres,p.apellidos,v.marca,v.modelo,v.estado
          FROM vehiculo v JOIN persona p ON p.id_persona=v.id_persona
          WHERE p.id_persona=:titular_ficha AND {scope} ORDER BY v.placa FETCH FIRST 100 ROWS ONLY""",
          {**binds,"titular_ficha":persona})
        return rows(cursor)


@router.get("/buscar")
def buscar(user: User, q: Annotated[str, Query(min_length=2, max_length=80)],
           pagina: Annotated[int, Query(ge=1)] = 1):
    role = user["roles"][0]
    binds = {"q": q.strip(), "offset": (pagina - 1) * 15}
    if len(q.strip()) < 2:
        return {"items": [], "siguiente": False}
    parts = []

    def include(category, title, key, source, scope, params, fields):
        # Todos los fragmentos son constantes o alcances construidos por el servidor.
        folded = lambda expr: f"TRANSLATE(UPPER({expr}), 'ÁÉÍÓÚÜÑ','AEIOUUN')"
        parts.append(f"""SELECT '{category}' categoria,{title} titulo,{key} clave FROM {source}
            WHERE {scope} AND INSTR({folded(fields)},{folded(':q')})>0""")
        binds.update(params)

    station, params = station_scope(user, "e.id_estacion")
    if role == "PROPIETARIO":
        station, params = "e.estado='ACTIVA'", {}
    include("Estaciones","e.nombre || ' · ' || e.municipio","e.codigo","estacion_servicio e",station,params,
            "e.nombre||' '||e.codigo||' '||e.departamento||' '||e.municipio")
    op, args = operation_scope(user)
    include("Operaciones","s.codigo_operacion","s.codigo_operacion",
            "solicitud_carga s JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud",op,args,"s.codigo_operacion")
    vehicle, args = vehicle_scope(user)
    include("Vehículos","v.placa||' · '||p.nombres||' '||p.apellidos","v.placa",
            "vehiculo v JOIN persona p ON p.id_persona=v.id_persona",vehicle,args,
            "v.placa||' '||v.rfid||' '||p.ci||' '||p.nombres||' '||p.apellidos")
    include("Propietarios","p.nombres||' '||p.apellidos","TO_CHAR(p.id_persona)",
            "vehiculo v JOIN persona p ON p.id_persona=v.id_persona",vehicle,args,"p.ci||' '||p.nombres||' '||p.apellidos")
    parts[-1]+=" GROUP BY p.id_persona,p.nombres,p.apellidos"
    for cat, table, alias, idcol in (("Alertas","alerta","a","id_alerta"),("Reclamos","reclamo","r","id_reclamo")):
        if role=="OPERADOR" or (cat=="Reclamos" and role in ("SUPERVISOR","AUDITOR")):
            continue
        scope, args = station_scope(user, alias+".id_estacion")
        if role=="PROPIETARIO":
            scope, args = alias+".id_persona=:titular", {"titular":owner_id(user)}
        include(cat,f"{alias}.tipo||' · '||{alias}.estado",f"TO_CHAR({alias}.{idcol})",f"{table} {alias}",
                scope,args,f"{alias}.{idcol}||' '||{alias}.tipo||' '||{alias}.estado")
    with connection() as db:
        cursor = db.cursor()
        cursor.execute("SELECT * FROM ("+" UNION ALL ".join(parts)+
                       ") ORDER BY categoria,titulo,clave OFFSET :offset ROWS FETCH NEXT 16 ROWS ONLY",binds)
        result = rows(cursor)
    return {"items":result[:15],"siguiente":len(result)>15}
