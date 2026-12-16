import { lazy, Suspense, useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, CarFront, ChevronRight, ClipboardList, Fuel, Gauge, LayoutDashboard, LogOut, MapPin, Moon, PanelLeft, Search, Sun } from 'lucide-react'
import { Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate, useParams } from 'react-router'
import { Brand } from '../components/Brand'
import { ApiError, api, post, roles, type Config, type User } from '../services/api'
import ActivityHistory from '../modules/workspace/ActivityHistory'
import DataSearch from '../components/DataSearch'
import Records from '../modules/workspace/Records'

const Dashboard = lazy(() => import('../modules/workspace/Dashboard'))
const Pos = lazy(() => import('../modules/pos/Pos'))
const OraclePos = lazy(() => import('../modules/pos/OraclePos'))
const OperationalForms = lazy(() => import('../modules/workspace/OperationalForms'))
const Reports = lazy(() => import('../modules/workspace/Reports'))
const Receipt = lazy(() => import('../modules/pos/Receipt'))
const Accounts = lazy(() => import('../modules/workspace/Accounts'))
const NationalAdmin = lazy(() => import('../modules/workspace/NationalAdmin'))
const StationAdmin = lazy(() => import('../modules/workspace/NationalAdmin').then(module => ({ default: module.StationAdmin })))
const sections = [
  { slug: '', label: 'Resumen', icon: LayoutDashboard, allow: Object.keys(roles) },
  { slug: 'cargas', label: 'Punto de abastecimiento', icon: Fuel, allow: ['OPERADOR'] },
  { slug: 'vehiculos', label: 'Mis vehículos', icon: CarFront, path: '/propietario/vehiculos', allow: ['PROPIETARIO'] },
  { slug: 'cupo', label: 'Mi cupo', icon: Gauge, path: '/propietario/cupo', allow: ['PROPIETARIO'] },
  { slug: 'historial', label: 'Mi historial', icon: ClipboardList, path: '/propietario/historial', allow: ['PROPIETARIO'] },
  { slug: 'estaciones', label: 'Estaciones', icon: MapPin, path: '/estaciones', paginated: true, allow: Object.keys(roles) },
  { slug: 'inventario', label: 'Inventario', icon: Fuel, path: '/inventario', paginated: true, allow: ['ADMIN_ESTACION', 'SUPERVISOR', 'ADMIN_CENTRAL', 'AUDITOR'] },
  { slug: 'alertas', label: 'Alertas', icon: Bell, path: '/alertas', paginated: true, allow: ['PROPIETARIO', 'ADMIN_ESTACION', 'SUPERVISOR', 'ADMIN_CENTRAL', 'AUDITOR'] },
  { slug: 'reclamos', label: 'Reclamos', icon: ClipboardList, path: '/reclamos', paginated: true, allow: ['PROPIETARIO', 'ADMIN_ESTACION', 'ADMIN_CENTRAL'] },
  { slug: 'auditoria', label: 'Auditoría', icon: ClipboardList, path: '/auditoria', paginated: true, allow: ['AUDITOR', 'ADMIN_CENTRAL'] },
  { slug: 'reportes', label: 'Reportes', icon: ClipboardList, allow: Object.keys(roles) },
  { slug: 'gestion', label: 'Usuarios y propietarios', icon: ClipboardList, allow: ['ADMIN_CENTRAL'] },
  { slug: 'politicas', label: 'Políticas y precios', icon: Gauge, allow: ['ADMIN_CENTRAL'] },
]

function AuditTrail(){
  const [filters,setFilters]=useState('')
  return <><form className="card report-filters" onSubmit={event=>{event.preventDefault()
    const params=new URLSearchParams()
    new FormData(event.currentTarget).forEach((value,key)=>{if(String(value).trim())params.set(key,String(value).trim())})
    setFilters(params.toString())
  }}>
    <label>Usuario (ID)<input type="number" name="usuario" min="1"/></label><label>Estación (ID)<input type="number" name="estacion" min="1"/></label>
    <label>Objeto<input name="objeto" maxLength={128}/></label><label>Operación<input name="accion" maxLength={30}/></label>
    <label>Desde<input name="desde" type="date"/></label><label>Hasta<input name="hasta" type="date"/></label>
    <button className="button secondary">Filtrar auditoría</button></form>
    <Records key={filters} path={'/auditoria?'+filters} paginated/></>
}

function OwnerDetail(){
  const {id}=useParams()
  return <section><h2>Propietario y vehículos autorizados</h2><Records path={'/propietarios/'+encodeURIComponent(id ?? '')+'/ficha'} vehicleLinks/></section>
}

function VehicleDetail() {
  const {plate} = useParams()
  return <><Records key={plate} path={'/vehiculos/'+encodeURIComponent(plate ?? '')}/><ActivityHistory plate={plate}/></>
}

function useOnline() {
  const [online, setOnline] = useState(navigator.onLine)
  useEffect(() => {
    const update = () => setOnline(navigator.onLine)
    window.addEventListener('online', update)
    window.addEventListener('offline', update)
    return () => { window.removeEventListener('online', update); window.removeEventListener('offline', update) }
  }, [])
  return online
}

export default function Workspace() {
  const query = useQuery({ queryKey: ['me'], queryFn: () => api<User>('/me'), retry: false })
  const config = useQuery({ queryKey: ['config'], queryFn: () => api<Config>('/config'), retry: false })
  const cache = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const online = useOnline()
  const [collapsed, setCollapsed] = useState(() => window.matchMedia('(max-width: 800px)').matches)
  const [dark, setDark] = useState(() => localStorage.getItem('siges-theme') === 'dark')
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('siges-theme', dark ? 'dark' : 'light')
  }, [dark])

  if (query.error instanceof ApiError && query.error.status === 401) {
    return <Navigate to={`/ingresar?volver=${encodeURIComponent(location.pathname)}`} replace/>
  }
  if (query.error || config.error) return <main className="reset-body"><Brand/><p className="error" role="alert">{(query.error ?? config.error)?.message}</p><Link to="/">Volver al inicio</Link></main>
  if (!query.data || !config.data) return <div className="skeleton" role="status">Cargando sesión…</div>
  const user = query.data
  const settings = config.data
  const demo = settings.mode === 'demo'
  const profile = roles[user.roles[0] as keyof typeof roles]
  const available = sections.filter(section => user.roles.some(role => section.allow.includes(role)))
    .filter(section => !demo || !['reclamos', 'reportes', 'politicas', 'gestion'].includes(section.slug))
  const current = available.find(section => `/app${section.slug ? '/' + section.slug : ''}` === location.pathname) ?? available[0]
  const fold = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
  const matches = search.trim() ? available.filter(item => fold(item.label).includes(fold(search.trim()))) : []
  const alerts = available.some(section => section.slug === 'alertas')
  const role = user.roles[0]

  async function signOut() {
    try {
      await post('/logout')
      cache.clear()
      navigate('/ingresar', { replace: true })
    } catch (reason) { setError((reason as Error).message) }
  }

  return <div className={collapsed ? 'workspace collapsed' : 'workspace'}>
    <aside className="sidebar"><Brand/><nav aria-label="Módulos">
      {available.map(({ slug, label, icon: Icon }) => <NavLink key={slug} to={slug ? `/app/${slug}` : '/app'} end title={label}
        onClick={() => { if (matchMedia('(max-width: 800px)').matches) setCollapsed(true) }}>
        <Icon size={19}/><span>{label}</span></NavLink>)}
    </nav><div className="sidebar-credit">DEVAST × UMSS</div></aside>
    <main className="workspace-main">
      <header className="topbar">
        <button className="icon-button" aria-label={collapsed ? 'Mostrar menú' : 'Plegar menú'} aria-expanded={!collapsed}
          onClick={() => setCollapsed(!collapsed)}><PanelLeft size={21}/></button>
        <div className="global-search" onKeyDown={e=>{
          if(e.key==='Escape'){setSearch('');e.currentTarget.querySelector('input')?.focus();return}
          if(!(e.target instanceof HTMLAnchorElement) || !['ArrowUp','ArrowDown'].includes(e.key)) return
          const links=Array.from(e.currentTarget.querySelectorAll<HTMLAnchorElement>('li a'))
          const index=links.indexOf(e.target)+(e.key==='ArrowUp'?-1:1)
          e.preventDefault()
          if(index<0)e.currentTarget.querySelector('input')?.focus();else links[Math.min(index,links.length-1)]?.focus()
        }}><Search size={17}/><input aria-label="Buscar módulos y registros" value={search} placeholder="Placa, CI, estación o módulo…" onChange={e => setSearch(e.target.value)}
          onKeyDown={e => { if (e.key === 'Escape') setSearch(''); if(e.key==='ArrowDown'){e.preventDefault(); e.currentTarget.parentElement?.querySelector<HTMLAnchorElement>('li a')?.focus()} }}/>
          {search.trim() && <ul>{matches.length ? matches.map(item => <li key={item.slug}><Link to={`/app${item.slug ? '/' + item.slug : ''}`}
            onClick={() => setSearch('')}>{item.label}</Link></li>) : demo && <li>Sin coincidencias</li>}{!demo && <DataSearch value={search} close={()=>setSearch('')}/>}</ul>}
        </div>
        <div className="top-actions">
          {alerts && <Link className="icon-button" to="/app/alertas" aria-label="Centro de alertas"><Bell size={20}/></Link>}
          <button className="icon-button" aria-label={dark ? 'Activar tema claro' : 'Activar tema oscuro'} onClick={() => setDark(!dark)}>{dark ? <Sun size={20}/> : <Moon size={20}/>}</button>
          <details className="profile"><summary aria-label="Menú de perfil">{user.nombre_completo.slice(0, 1).toUpperCase()}</summary>
            <div><strong>{user.nombre_completo}</strong><small>{profile}</small><button onClick={() => void signOut()}><LogOut size={17}/> Cerrar sesión</button></div>
          </details>
        </div>
      </header>
      <div className="workspace-content">
        <div className="breadcrumbs"><Link to="/app">Panel</Link><ChevronRight size={15}/><span>{current?.label}</span></div>
        <div className="workspace-title"><div><p className="eyebrow">{profile}</p><h1>{location.pathname.startsWith('/app/comprobantes/') ? 'Comprobantes' : current?.label}</h1></div>
          <span className={online ? 'status' : 'status disconnected'}><span/>{online ? 'En línea' : 'Sin conexión'}</span>
        </div>
        {demo && <p className="demo-notice">Demostración local · Datos sintéticos y operaciones en memoria.</p>}
        {!online && <p className="error" role="status">Se perdió la conexión. Las operaciones de carga requieren acceso al servidor.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <Suspense fallback={<div className="skeleton" role="status">Abriendo módulo…</div>}>
          <Routes>
            {!demo && <Route path="propietarios/:id" element={<OwnerDetail/>}/>}
            {!demo && <Route path="ficha/:plate" element={<VehicleDetail/>}/>}
            <Route index element={<Dashboard user={user} demo={demo}/>}/>
            {!demo && <Route path="comprobantes/:codigo" element={<Receipt/>}/>}
            {available.filter(item => item.slug).map(item => <Route key={item.slug} path={item.slug}
              element={item.slug === 'cargas' ? (demo ? <Pos config={settings}/> : <OraclePos enabled={settings.biometria_simulada}/>)
                : item.slug === 'gestion' ? <Accounts/>
                : item.slug === 'reportes' ? <Reports/> : item.slug === 'politicas' ? <NationalAdmin/> : <>
                {!demo && role === 'ADMIN_CENTRAL' && item.slug === 'estaciones' && <StationAdmin/>}
                {!demo && role === 'ADMIN_ESTACION' && item.slug === 'inventario' && <OperationalForms key="inventario" modes={['recepcion', 'medicion']}/>}
                {!demo && item.slug === 'reclamos' && role !== 'ADMIN_CENTRAL' && <OperationalForms key="reclamos"
                  modes={[role === 'PROPIETARIO' ? 'reclamo' : 'resolver-reclamo']}/>}
                {!demo && item.slug === 'alertas' && ['ADMIN_ESTACION', 'SUPERVISOR', 'ADMIN_CENTRAL'].includes(role)
                  && <OperationalForms key="alertas" modes={['resolver-alerta']}/>}
                {!demo && item.slug==='historial' ? <ActivityHistory/> : !demo && item.slug==='auditoria' ? <AuditTrail/> : <Records vehicleLinks={!demo && item.slug==='vehiculos'} key={item.path+location.search} initialFilter={new URLSearchParams(location.search).get('buscar') ?? ''} path={item.path!} paginated={item.paginated && !demo} receipts={!demo && item.slug === 'historial'}/> }
              </>}/>)}
            <Route path="*" element={<Navigate to="/app" replace/>}/>
          </Routes>
        </Suspense>
      </div>
    </main>
  </div>
}
