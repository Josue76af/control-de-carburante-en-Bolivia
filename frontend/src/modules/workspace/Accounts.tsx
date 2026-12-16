import { useEffect, useState, type FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api, post, roles } from '../../services/api'
import { display } from '../../services/presentacion'

const base = '/administracion/gestion/'
const states = ['ACTIVO', 'INACTIVO', 'BLOQUEADO']
type Row = {
  id_persona?: number; id_usuario?: number; ci?: string; nombres?: string; apellidos?: string
  usuario?: string; nombre_completo?: string; rol?: keyof typeof roles; correo?: string
  telefono?: string; estado: string; fecha_registro: string; editable?: number
}
type Station = { id_estacion: number; nombre: string; codigo: string; estado: string }
type Vehicle = { placa: string; marca: string; modelo: string; combustible: string; estado: string }
type Mode = 'new' | 'edit' | 'reset' | 'detail'
type Page<T> = {items: T[]; total: number}

function StationField() {
  const [page, setPage] = useState(1)
  const query = useQuery({queryKey: ['gestion', 'stations', page],
    queryFn: () => api<Page<Station>>('/estaciones?limite=100&pagina='+page)})
  return <>
    <label>Estación asignada<select key={page} required name="id_estacion" defaultValue="">
      <option value="">Seleccione una estación activa</option>
      {query.data?.items.filter(s=>s.estado==='ACTIVA').map(s=>
        <option value={s.id_estacion} key={s.id_estacion}>{s.codigo} · {s.nombre}</option>)}
    </select></label>
    {query.isPending && <p role="status">Cargando estaciones…</p>}
    {query.error && <p role="alert">{query.error.message}</p>}
    {(query.data?.total ?? 0)>100 && <div className="pagination">
      <button type="button" disabled={page===1} onClick={()=>setPage(page-1)}>Anterior</button>
      <button type="button" disabled={page*100>=(query.data?.total ?? 0)} onClick={()=>setPage(page+1)}>Siguiente</button>
    </div>}
  </>
}

function Detail({row}: {row: Row}) {
  const owner = useQuery({queryKey:['gestion','owner',row.id_persona],enabled:!!row.id_persona,
    queryFn:()=>api<Row & {vehiculos:Vehicle[]}>(base+'propietarios/'+row.id_persona)})
  const stations = useQuery({queryKey:['gestion','assignments',row.id_usuario],enabled:!!row.id_usuario,
    queryFn:()=>api<Station[]>(base+'usuarios/'+row.id_usuario+'/estaciones')})
  const result = row.id_persona ? owner : stations
  if (result.error) return <p role="alert">{result.error.message}</p>
  if (result.isPending) return <p role="status">Consultando ficha…</p>
  const person = owner.data ?? row
  return <>
    <h3>{person.nombre_completo ?? [person.nombres,person.apellidos].join(' ')}</h3>
    <p>{person.estado} · Registro {display(person.fecha_registro)}</p>
    <p>{person.correo || 'Sin correo'} · {person.telefono || person.usuario || 'Sin teléfono'}</p>
    {person.ci && <p>CI {person.ci}</p>}
    {owner.data && <><h4>Vehículos</h4>
      {!owner.data.vehiculos.length && <p>Sin vehículos registrados.</p>}
      {owner.data.vehiculos.map(v=><p key={v.placa}><Link to={'/app/ficha/'+encodeURIComponent(v.placa)}>{v.placa}</Link> · {v.marca} {v.modelo} · {v.combustible} · {v.estado}</p>)}</>}
    {stations.data && <><p>{person.rol && roles[person.rol]}</p>
      <p>Estaciones vigentes · {stations.data.map(s=>s.codigo+' '+s.nombre).join(', ') || 'Sin asignaciones'}</p></>}
  </>
}

export default function Accounts() {
  const [owners,setOwners] = useState(true)
  return <>
    <div className="actions">
      <button className={'button '+(owners?'primary':'secondary')} aria-pressed={owners} onClick={()=>setOwners(true)}>Propietarios</button>
      <button className={'button '+(!owners?'primary':'secondary')} aria-pressed={!owners} onClick={()=>setOwners(false)}>Usuarios del sistema</button>
    </div>
    <Directory key={String(owners)} owners={owners}/>
  </>
}

function Directory({owners}: {owners:boolean}) {
  const cache = useQueryClient()
  const [page,setPage] = useState(1)
  const [term,setTerm] = useState('')
  const [search,setSearch] = useState('')
  const [state,setState] = useState('')
  const [filter,setFilter] = useState('')
  const [role,setRole] = useState('PROPIETARIO')
  const [record,setRecord] = useState<Row>()
  const [mode,setMode] = useState<Mode>()
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [notice,setNotice] = useState('')
  const path = base+(owners?'propietarios':'usuarios')
  useEffect(()=>{
    const timer = window.setTimeout(()=>{setSearch(term);setPage(1)},300)
    return ()=>window.clearTimeout(timer)
  },[term])
  const params = new URLSearchParams({buscar:search,pagina:String(page),limite:'15'})
  if(state) params.set('estado',state)
  if(filter) params.set('rol',filter)
  const list = useQuery({queryKey:['gestion',path,params.toString()],
    queryFn:({signal})=>api<Page<Row>>(path+'?'+params,{signal})})
  const id = (row:Row)=>row.id_persona ?? row.id_usuario
  function open(next?:Mode, row?:Row) {
    setRecord(row)
    setRole('PROPIETARIO')
    setError('')
    setNotice('')
    setMode(next)
  }
  async function submit(url:string, body:object) {
    if(busy) return
    setBusy(true)
    setNotice('')
    setError('')
    try {
      await post(url,body)
      open()
      setNotice('Cambios guardados.')
      await cache.invalidateQueries()
    } catch(reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }
  function save(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    if(mode==='reset' && !window.confirm('¿Cambiar la contraseña y cerrar las sesiones de esta cuenta?')) return
    const body = Object.fromEntries(Object.entries(values).map(([key,value])=>[key,value || null]))
    void submit(path+(record?'/'+id(record):'')+(mode==='reset'?'/clave':''),body)
  }
  function changeState(row:Row, estado:string) {
    const subject = row.usuario ?? row.ci
    if(window.confirm('¿Cambiar el estado de '+subject+' a '+estado+'?'+(estado==='ACTIVO'?'':' Se cerrarán las sesiones vinculadas.'))) {
      void submit(path+'/'+id(row)+'/estado',{estado})
    }
  }
  return <section className="card record-actions">
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {mode ? <>
      <button className="button secondary" disabled={busy} onClick={()=>open()}>Volver al listado</button>
      {mode==='detail' && record ? <Detail row={record}/> :
      <form onSubmit={save}>
        <h3>{mode==='reset'?'Restablecer contraseña':mode==='new'?'Registro':'Editar datos'} · {record?.usuario ?? record?.ci ?? (owners?'Propietario':'Cuenta')}</h3>
        {mode!=='reset' && <>
          {owners ? <>
            {mode==='new' && <label>CI<input required name="ci" inputMode="numeric" pattern="[0-9]{8}" maxLength={8} title="Ocho dígitos"/></label>}
            <label>Nombres<input required name="nombres" maxLength={100} defaultValue={record?.nombres}/></label>
            <label>Apellidos<input required name="apellidos" maxLength={120} defaultValue={record?.apellidos}/></label>
            <label>Teléfono<input name="telefono" type="tel" pattern="([+]591)?[0-9]{8}" title="Ocho dígitos, con prefijo +591 opcional" defaultValue={record?.telefono ?? ''}/></label>
          </> : <>
            <label>Nombre completo<input required name="nombre_completo" minLength={2} maxLength={150} defaultValue={record?.nombre_completo}/></label>
            {mode==='new' && <>
              <label>Usuario<input required name="usuario" autoComplete="off" pattern="[a-zA-Z][a-zA-Z0-9_.\-]{2,59}" title="Empiece con letra y use de 3 a 60 caracteres"/></label>
              <label>Rol<select name="rol" value={role} onChange={e=>setRole(e.target.value)}>
                {Object.entries(roles).map(([key,label])=><option key={key} value={key}>{label}</option>)}
              </select></label>
              {role==='PROPIETARIO' ? <label>CI del propietario para ingresar<input required name="ci" inputMode="numeric" pattern="[0-9]{8}" maxLength={8}/></label>
                : role!=='ADMIN_CENTRAL' && <StationField/>}
            </>}
          </>}
          <label>Correo<input type="email" name="correo" maxLength={254} defaultValue={record?.correo ?? ''}/></label>
        </>}
        {!owners && mode!=='edit' && <label>Nueva contraseña<input required type="password" name="clave" autoComplete="new-password" minLength={12} maxLength={256}/><small>Mínimo 12 caracteres</small></label>}
        <button className="button primary" disabled={busy}>{busy?'Guardando…':'Guardar'}</button>
      </form>}
    </> : <>
      <div className="report-filters">
        <label>Buscar<input type="search" maxLength={80} placeholder={owners?'CI, nombre o apellido':'Usuario, nombre o CI'} value={term} onChange={e=>setTerm(e.target.value)}/></label>
        <label>Estado<select value={state} onChange={e=>{setState(e.target.value);setPage(1)}}><option value="">Todos</option>
          {states.map(s=><option key={s}>{s}</option>)}</select></label>
        {!owners && <label>Rol<select value={filter} onChange={e=>{setFilter(e.target.value);setPage(1)}}><option value="">Todos</option>
          {Object.entries(roles).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>}
        <button className="button primary" disabled={busy} onClick={()=>open('new')}>{owners?'Nuevo propietario':'Nueva cuenta'}</button>
      </div>
      {list.isPending && <p role="status">Consultando registros…</p>}
      {list.error && <p className="error" role="alert">{list.error.message}</p>}
      {list.data && <>
        {list.data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>{owners?'CI':'Usuario'}</th><th>Nombre</th>{!owners && <th>Rol</th>}<th>Estado</th><th>Registro</th><th>Acciones</th></tr></thead>
          <tbody>{list.data.items.map(row=><tr key={id(row)}>
            <td>{row.usuario ?? row.ci}</td><td>{row.nombre_completo ?? [row.nombres,row.apellidos].join(' ')}</td>
            {!owners && <td>{row.rol && roles[row.rol] || 'Histórico'}</td>}
            <td>{row.estado}</td><td>{display(row.fecha_registro)}</td>
            <td><div className="actions"><button disabled={busy} onClick={()=>open('detail',row)}>Ficha</button>
              {(owners || !!row.editable) && <>
                <button disabled={busy} onClick={()=>open('edit',row)}>Editar</button>
                {!owners && <button disabled={busy} onClick={()=>open('reset',row)}>Restablecer clave</button>}
                {states.filter(s=>s!==row.estado).map(s=><button disabled={busy} key={s} onClick={()=>changeState(row,s)}>
                  {s==='ACTIVO'?'Activar':s==='BLOQUEADO'?'Bloquear':'Desactivar'}</button>)}
              </>}
            </div></td>
          </tr>)}</tbody>
        </table></div> : <p className="empty">Sin coincidencias.</p>}
        <div className="pagination"><button disabled={page===1} onClick={()=>setPage(page-1)}>Anterior</button>
          <span>Página {page} · {list.data.total} registros</span>
          <button disabled={page*15>=list.data.total} onClick={()=>setPage(page+1)}>Siguiente</button></div>
      </>}
    </>}
  </section>
}
