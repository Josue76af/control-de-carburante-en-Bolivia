import { useCallback, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Records from './Records'
import { Link } from 'react-router'
import { api } from '../../services/api'
import StationMap, { type Station } from '../public/StationMap'

type Tank = {id_tanque: number; estacion: string; codigo: string; combustible: string; saldo_estimado_l: number; capacidad_max_l: number}
type Quota = {renovacion?:string; litros_asignados: number; litros_disponibles: number; litros_consumidos: number}
const fmt = new Intl.NumberFormat('es-BO',{maximumFractionDigits: 2})

export default function RoleDetails({role,refresh,departmentFilter,onStation,onDepartment}: {role: string; refresh: number; departmentFilter: string; onStation:(id:number)=>void; onDepartment:(value:string)=>void}) {
  const showMap = ['PROPIETARIO','SUPERVISOR','ADMIN_CENTRAL'].includes(role)
  const [department,setDepartment] = useState('')
  const [tank,setTank] = useState<number | null>(null)
  const [page,setPage] = useState(1)
  const stations = useQuery({queryKey:['station-map',role,page],enabled:showMap,refetchInterval:refresh || false,
    queryFn:({signal})=>api<{items: (Station & {id_estacion:number})[];total:number}>('/estaciones?limite=100&pagina='+page,{signal})})
  const mapped = useMemo(()=>stations.data?.items.filter(s=>Number.isFinite(s.latitud) && Number.isFinite(s.longitud)
    && (!(departmentFilter || department) || s.departamento === (departmentFilter || department))) ?? [],[stations.data,department,departmentFilter])
  const select = useCallback((s:Station)=>{const match=stations.data?.items.find(x=>x===s); if(match) onStation(match.id_estacion)},[stations.data,onStation])
  const quota = useQuery({queryKey:['quota-dashboard'],enabled:role==='PROPIETARIO',refetchInterval:refresh || false,
    queryFn:({signal})=>api<Quota>('/propietario/cupo',{signal})})
  const inventory = useQuery({queryKey:['tank-dashboard',page],enabled:role==='ADMIN_ESTACION',refetchInterval:refresh || false,
    queryFn:({signal})=>api<{items:Tank[];total:number}>('/inventario?limite=20&pagina='+page,{signal})})
  const error = stations.error || quota.error || inventory.error
  const totalPages = Math.ceil(role==='ADMIN_ESTACION' ? (inventory.data?.total ?? 0)/20 : (stations.data?.total ?? 0)/100)
  return <>
    {error && <p className="error" role="alert">{error.message}</p>}
    {quota.data && <section className="card"><h2>Mi cupo semanal</h2><p>{fmt.format(quota.data.litros_disponibles)} L disponibles de {fmt.format(quota.data.litros_asignados)} L</p>
      <progress aria-label="Cupo utilizado" max={quota.data.litros_asignados} value={quota.data.litros_consumidos}/><p>{quota.data.litros_asignados>0 ? fmt.format(100*quota.data.litros_consumidos/quota.data.litros_asignados) : '—'} % utilizado</p>
      {quota.data.renovacion && <p>Próxima renovación · {quota.data.renovacion}</p>}
      <Link to="/app/historial">Consultar consumos y comprobantes</Link></section>}
    {inventory.data && <section className="card"><h2>Niveles de los tanques</h2>{inventory.data.items.map(t=><div key={t.id_tanque}>
      <button onClick={()=>setTank(t.id_tanque)}>{t.estacion} · {t.codigo}</button><p>{t.combustible} · {fmt.format(t.saldo_estimado_l)} de {fmt.format(t.capacidad_max_l)} L</p>
      <meter aria-label={'Nivel de '+t.codigo} min={0} max={t.capacidad_max_l} value={t.saldo_estimado_l}/></div>)}
      {!inventory.data.items.length && <p>Sin tanques en el alcance asignado.</p>}</section>}
    {tank!==null && role==='ADMIN_ESTACION' && <section><h2>Movimientos, mediciones y alertas del tanque</h2><button onClick={()=>setTank(null)}>Cerrar historial</button><Records key={tank} path={'/inventario/'+tank+'/historial'} paginated/></section>}
    {showMap && stations.data && <section className="card"><h2>Estaciones disponibles</h2><label>Departamento del mapa<select value={role==='PROPIETARIO' ? department : departmentFilter} onChange={e=>role==='PROPIETARIO' ? setDepartment(e.target.value) : onDepartment(e.target.value)}>
      <option value="">Todos</option>{[...new Set(stations.data.items.map(s=>s.departamento))].sort().map(d=><option key={d}>{d}</option>)}</select></label>
      {mapped.length ? <StationMap key={department+page} stations={mapped} onSelect={select}/> : <p>Sin estaciones con coordenadas para esta selección.</p>}</section>}
    {totalPages>1 && <div className="pagination"><button disabled={page===1} onClick={()=>{setPage(page-1);setDepartment('')}}>Anterior</button>{page} / {totalPages}<button disabled={page>=totalPages} onClick={()=>{setPage(page+1);setDepartment('')}}>Siguiente</button></div>}
  </>
}
