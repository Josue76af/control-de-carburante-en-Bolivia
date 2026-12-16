import { display } from '../../services/presentacion'
import { lazy, Suspense, useCallback, useState } from 'react'
const RoleDetails = lazy(()=>import('./RoleDetails'))
import Records from './Records'
import ProjectIndicators from './ProjectIndicators'
import { Link } from 'react-router'
import type { User } from '../../services/api'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, ChartNoAxesColumn, Fuel, Gauge } from 'lucide-react'
import { api } from '../../services/api'

type Summary = { secciones?: {titulo:string; filas:Record<string,string|number|null>[]; destino:string; vacio:string}[]; distribucion?: {titulo:string; filas:{categoria:string; litros:number; operaciones:number; monto_bs:number; porcentaje:number}[]}; indicadores: { titulo: string; valor: number; unidad?: string; destino?: string; anterior?: number; operaciones?:boolean }[]; serie: { fecha: string; litros: number }[] }
const icons = [Activity, Fuel, Gauge, ChartNoAxesColumn]
const numbers = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 2 })

const profiles: Record<string, {title: string; links: [string,string][]}> = {
  PROPIETARIO: {title: 'Mi consumo', links: [['Cupo semanal','cupo'],['Vehículos habilitados','vehiculos'],['Comprobantes','historial'],['Mis reclamos','reclamos']]},
  OPERADOR: {title: 'Mi turno', links: [['Iniciar abastecimiento','cargas'],['Últimas cargas','reportes?tipo=vehiculos']]},
  ADMIN_ESTACION: {title: 'Control de estación', links: [['Niveles de tanques','inventario'],['Ventas por operador','reportes?tipo=operadores'],['Recepciones','reportes?tipo=recepciones'],['Reclamos','reclamos']]},
  SUPERVISOR: {title: 'Supervisión regional', links: [['Estaciones asignadas','estaciones'],['Autonomía','reportes?tipo=autonomia'],['Trayectos incompatibles','reportes?tipo=trayectos']]},
  ADMIN_CENTRAL: {title: 'Gestión nacional', links: [['Consumo por departamento','reportes?tipo=departamentos'],['Concentración de compras','reportes?tipo=concentracion'],['Políticas y precios','politicas']]},
  AUDITOR: {title: 'Fiscalización', links: [['Auditoría funcional','auditoria'],['Clasificación de alertas','reportes?tipo=alertas'],['Historial de cargas','reportes?tipo=vehiculos']]},
}
export default function Dashboard({user,demo}: {user: User; demo: boolean}) {
  const cache = useQueryClient()
  const refreshDashboard = () => cache.invalidateQueries({predicate: entry =>
    ['dashboard','project','quota-dashboard','tank-dashboard','station-map','records'].includes(String(entry.queryKey[0]))})
  const profile = profiles[user.roles[0]]
  const [days,setDays] = useState(user.roles[0] === 'OPERADOR' && !demo ? 1 : 7)
  const [end,setEnd] = useState('')
  const [station,setStation] = useState('')
  const selectStation = useCallback((id:number)=>setStation(String(id)),[])
  const [department,setDepartment] = useState('')
  const [municipality,setMunicipality] = useState('')
  const [fuel,setFuel] = useState('')
  const filters = new URLSearchParams({dias:String(days)})
  for(const [key,value] of Object.entries({hasta:end,estacion:station,departamento:department,municipio:municipality,combustible:fuel})) if(value) filters.set(key,value)
  const [refresh,setRefresh] = useState(0)
  const query = useQuery({ queryKey: ['dashboard',user.id_usuario,filters.toString()], refetchInterval: refresh || false, queryFn: ({ signal }) => api<Summary>('/resumen?'+filters, { signal }) })
  const [detail,setDetail] = useState(false)
  const last = end || new Intl.DateTimeFormat('en-CA',{timeZone:'America/La_Paz',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())
  const first = new Date(last+'T12:00:00Z')
  first.setUTCDate(first.getUTCDate()-days+1)
  const activity = new URLSearchParams(filters)
  activity.delete('dias')
  activity.set('desde',first.toISOString().slice(0,10)); activity.set('hasta',last)
  if (query.isPending) return <div className="card skeleton" role="status">Cargando indicadores…</div>
  if (query.error) return <section className="card"><p className="error" role="alert">{query.error.message}</p><button onClick={()=>{setEnd('');setDepartment('');setMunicipality('');setStation('');setFuel('');void query.refetch()}}>Restablecer y reintentar</button></section>
  return <>
    <section className="card dashboard-head"><h2>{profile.title}</h2><p>{user.roles[0] === 'PROPIETARIO' ? 'Hola, ' : ''}{user.nombre_completo}</p>
      <nav aria-label="Acciones del perfil">{profile.links.filter(([,to]) => !demo || !/^(reportes|reclamos|politicas)/.test(to)).map(([label,to]) => <Link key={to} to={'/app/'+to}>{label}</Link>)}</nav>
      <div className="dashboard-controls">{!demo && <label>Período<select value={days} onChange={e=>setDays(Number(e.target.value))}>{[1,7,30].map(n=><option key={n} value={n}>{n === 1 ? 'Hoy' : n+' días'}</option>)}</select></label>}
      {!demo && <><label>Hasta<input type="date" value={end} onChange={e=>setEnd(e.target.value)}/></label>
        <label>Combustible<select value={fuel} onChange={e=>setFuel(e.target.value)}><option value="">Todos</option><option value="GASOLINA">Gasolina</option><option value="DIESEL">Diésel</option></select></label>
        {['ADMIN_CENTRAL','SUPERVISOR'].includes(user.roles[0]) && <><label>Departamento<select value={department} onChange={e=>{setDepartment(e.target.value);setStation('')}}><option value="">Todos</option>{['Beni','Chuquisaca','Cochabamba','La Paz','Oruro','Pando','Potosí','Santa Cruz','Tarija'].map(d=><option key={d}>{d}</option>)}</select></label>
        <label>Municipio<input defaultValue={municipality} onBlur={e=>setMunicipality(e.target.value.trim())}/></label></>}
        {station && <button onClick={()=>setStation('')}>Quitar filtro de estación</button>}</>}
      <label>Actualización<select value={refresh} onChange={e=>setRefresh(Number(e.target.value))}><option value={0}>Manual</option><option value={60000}>Cada minuto</option><option value={300000}>Cada 5 minutos</option></select></label>
      <button className="button secondary" onClick={()=>void refreshDashboard()} disabled={query.isFetching}>Actualizar</button>
      <small>Actualizado a las {new Date(query.dataUpdatedAt).toLocaleTimeString('es-BO',{timeZone:'America/La_Paz',hour12:false})}</small></div>
    </section>
    {user.roles[0]==='AUDITOR' && <p className="hint">Auditoría funcional de SIGES-BO. Los eventos visibles corresponden a cargas de estaciones autorizadas. Los accesos fallidos sin estación y la auditoría nativa de Oracle requieren una fuente con alcance verificable.</p>}
    <div className="metrics">{query.data.indicadores.map(({ titulo, valor, unidad, destino, anterior, operaciones }, index) => {
      const Icon = icons[index % icons.length]
      return <article className="card metric" key={titulo}><span className="feature-icon"><Icon size={19}/></span>
        <p>{titulo}</p><strong>{numbers.format(valor)} {unidad && <small>{unidad}</small>}</strong>{anterior !== undefined && <small>Período anterior · {numbers.format(anterior)} {unidad}</small>}{!demo && (anterior !== undefined || operaciones) && <button type="button" onClick={()=>setDetail(true)}>Ver operaciones</button>}{destino && <Link to={'/app/'+destino}>Consultar detalle</Link>}</article>
    })}</div>
    {detail && !demo && <section><h2>Operaciones del período</h2><button onClick={()=>setDetail(false)}>Cerrar detalle</button><Records key={activity.toString()} path={'/actividad?'+activity} paginated receipts/></section>}
    <section className="card chart"><h2>Litros despachados por día</h2><p className="hint">{days === 1 ? "Hoy" : "Últimos "+days+" días"} · {end ? display(end) : 'hasta hoy'} · Hora de Bolivia</p>
      {query.data.serie.length ? <ol className="day-volumes" aria-label="Litros despachados por día">
        {query.data.serie.map(row=><li key={row.fecha} title={row.fecha+' · '+numbers.format(row.litros)+' L'}>
          <span>{row.fecha.split('-').reverse().join('/')}</span>
          <meter aria-label={'Litros del '+row.fecha} value={row.litros} min={0} max={Math.max(1,...query.data.serie.map(item=>item.litros))}/>
          <strong>{numbers.format(row.litros)} L</strong>
        </li>)}</ol> : <p className="empty">No hay cargas completadas en el período.</p>}
    </section>
    {query.data.distribucion && <section className="card"><h2>{query.data.distribucion.titulo}</h2>
      {query.data.distribucion.filas.length ? <div className="table-wrap"><table><thead><tr><th>Grupo</th><th>Operaciones</th><th>Litros</th><th>Ventas (Bs)</th><th>Participación</th></tr></thead>
        <tbody>{query.data.distribucion.filas.map(row=><tr key={row.categoria}><th>{row.categoria}</th><td>{row.operaciones}</td><td>{numbers.format(row.litros)}</td>
        <td>{numbers.format(row.monto_bs)}</td><td>{numbers.format(row.porcentaje)} %</td></tr>)}</tbody></table></div> : <p>Sin operaciones para estos filtros.</p>}</section>}
    {!demo && ['ADMIN_CENTRAL','ADMIN_ESTACION','AUDITOR','SUPERVISOR'].includes(user.roles[0]) &&
      <ProjectIndicators refresh={refresh}/>}
    {query.data.secciones?.map(section=><details key={section.titulo} className="card dashboard-section"><summary>{section.titulo}</summary>
      {section.filas.length ? <div className="table-wrap"><table><thead><tr>{Object.keys(section.filas[0]).map(k=><th key={k}>{k.replace(/_/g,' ')}</th>)}</tr></thead>
        <tbody>{section.filas.map((row,index)=><tr key={index}>{Object.entries(row).map(([k,v])=><td key={k}>{k==='placa' ? <Link to={'/app/ficha/'+v}>{v}</Link> : display(v)}</td>)}</tr>)}</tbody></table></div> : <p>{section.vacio}</p>}
      <Link to={'/app/'+section.destino}>Abrir módulo</Link></details>)}
    {!demo && <Suspense fallback={<p role="status">Cargando detalle…</p>}><RoleDetails onDepartment={value=>{setDepartment(value);setStation('')}} role={user.roles[0]} refresh={refresh} departmentFilter={department} onStation={selectStation}/></Suspense>}
  </>
}
