import React, { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import DataView from './DataView'
import './style.css'

type User = { id_usuario: number; usuario: string; nombre_completo: string; roles: string[] }
type Vehicle = { placa: string; nombres: string; apellidos: string; estado: string; persona_estado: string; capacidad_tanque_l: number; id_combustible: number }
type Nozzle = { id_manguera: number; codigo: string; estacion: string; id_estacion: number; saldo_estimado_l: number; id_combustible: number }
type Result = { aprobada?: boolean; confirmada?: boolean; monto_total_bs: number; detalles: { tarifa_aplicada: string; litros: number; precio_unitario_bs: number; subtotal_bs: number }[]; validaciones: string[]; id_carga?: number }
type Example = { placa: string; escenario: string }

const demoRoles = [
  ['PROPIETARIO', 'Propietario'], ['OPERADOR', 'Operador de estación'],
  ['ADMIN_ESTACION', 'Administrador de estación'], ['SUPERVISOR', 'Supervisor'],
  ['ADMIN_CENTRAL', 'Administrador central'], ['AUDITOR', 'Auditor'],
]

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, { credentials: 'include', headers: { 'Content-Type': 'application/json' }, ...options })
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail || 'No se pudo completar la solicitud')
  return data as T
}

function App() {
  const [user, setUser] = useState<User | null>(null)
  const [demoMode, setDemoMode] = useState(false)
  const [counts, setCounts] = useState<Record<string, number>>({})
  const [examples, setExamples] = useState<Example[]>([])
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [plate, setPlate] = useState('')
  const [vehicle, setVehicle] = useState<Vehicle | null>(null)
  const [nozzles, setNozzles] = useState<Nozzle[]>([])
  const [nozzleId, setNozzleId] = useState('')
  const [liters, setLiters] = useState('')
  const [biometric, setBiometric] = useState(false)
  const [code, setCode] = useState(crypto.randomUUID())
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dark, setDark] = useState(localStorage.getItem('theme') === 'dark')
  useEffect(() => { api<User>('/me').then(setUser).catch(() => {}) }, [])
  useEffect(() => {
    api<{ mode: string; counts?: Record<string, number> }>('/config').then(config => {
      setDemoMode(config.mode === 'demo')
      setCounts(config.counts ?? {})
    }).catch(() => {})
  }, [])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('theme', dark ? 'dark' : 'light')
  }, [dark])
  useEffect(() => {
    if (user?.roles.includes('OPERADOR')) api<Nozzle[]>('/mangueras').then(setNozzles).catch(e => setError(e.message))
  }, [user])
  useEffect(() => {
    if (demoMode && user) api<Example[]>('/demo/examples').then(setExamples).catch(() => {})
  }, [demoMode, user])

  async function selectRole(role: string) {
    setBusy(true); setError('')
    try {
      await api('/demo/role', { method: 'POST', body: JSON.stringify({ role }) })
      setUser(await api<User>('/me'))
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function login(event: React.FormEvent) {
    event.preventDefault(); setError(''); setBusy(true)
    try {
      await api('/login', { method: 'POST', body: JSON.stringify({ usuario: username, clave: password }) })
      setUser(await api<User>('/me'))
      setPassword('')
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  async function search(event: React.FormEvent) {
    event.preventDefault(); setError(''); setResult(null); setBusy(true)
    try { setVehicle(await api<Vehicle>(`/vehiculos/${encodeURIComponent(plate.trim())}`)) }
    catch (e) { setVehicle(null); setError((e as Error).message) } finally { setBusy(false) }
  }
  async function load(mode: 'simular' | 'confirmar') {
    setBusy(true); setError('')
    try {
      const data = await api<Result>(`/cargas/${mode}`, { method: 'POST', body: JSON.stringify({ placa: plate.trim(), id_manguera: Number(nozzleId), litros: Number(liters), biometria_simulada: biometric, codigo_operacion: code }) })
      setResult(data)
      if (mode === 'confirmar') setCode(crypto.randomUUID())
    } catch (e) { setError((e as Error).message); setResult(null) } finally { setBusy(false) }
  }

  return <div className="shell">
    <aside className="sidebar"><div className="brand"><span className="brand-mark">C</span><div><strong>CARBURANTES</strong><small>Control y abastecimiento</small></div></div><div className="nav-label">PLATAFORMA</div><div className="nav-current">▦ &nbsp; Operaciones</div><div className="side-bottom">UMSS · Taller de Base de Datos</div></aside>
    <main className="main"><header className="topbar"><span>Sistema de control de carburantes</span><div className="top-actions"><button className="text-button" onClick={() => setDark(!dark)}>{dark ? '☀ Claro' : '◐ Oscuro'}</button>{user && <><span className="user">{user.nombre_completo}<small>{user.roles.join(', ')}</small></span><button className="text-button" onClick={async () => { await api('/logout', { method: 'POST' }); setUser(null); setVehicle(null); setResult(null) }}>Salir</button></>}</div></header>
      {!user ? demoMode ? <section className="login-wrap"><div className="login-card demo-entry"><div className="eyebrow">VISTA LOCAL · DATOS SINTÉTICOS</div><h1>Explora el sistema</h1><p>Elige un perfil para recorrer sus funciones sin contraseña.</p><div className="demo-counts">{Object.entries(counts).map(([label, value]) => <span key={label}><strong>{value.toLocaleString('es-BO')}</strong>{label}</span>)}</div><div className="role-list">{demoRoles.map(([role, label]) => <button className="role-button" key={role} disabled={busy} onClick={() => selectRole(role)}>{label}<span>→</span></button>)}</div>{error && <div className="error" role="alert">{error}</div>}</div></section> : <section className="login-wrap"><div className="login-card"><div className="eyebrow">ACCESO AUTORIZADO</div><h1>Bienvenido</h1><p>Ingrese con su cuenta para consultar el sistema Oracle.</p><form onSubmit={login}><label>Usuario<input value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" required /></label><label>Contraseña<input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required /></label><button className="primary" disabled={busy}>Iniciar sesión</button></form>{error && <div className="error" role="alert">{error}</div>}</div></section> : <div className="content"><div className="eyebrow">OPERACIONES / CONSULTA</div><h1>Abastecimiento</h1><p className="subtitle">Consulta de vehículo y validación de carga en tiempo real.</p>{demoMode && <div className="demo-notice">Vista local con datos sintéticos. Las confirmaciones afectan solo esta sesión de demostración.</div>}{demoMode && user.roles.includes('OPERADOR') && <div className="examples">{examples.map(item => <button key={item.placa} onClick={() => { setPlate(item.placa); setVehicle(null); setResult(null) }}><strong>{item.placa}</strong><span>{item.escenario}</span></button>)}</div>}<div className="grid"><section className="card"><div className="section-head"><span className="step">01</span><h2>Buscar vehículo</h2></div><form onSubmit={search} className="inline-form"><label>Placa<input value={plate} onChange={e => { setPlate(e.target.value.toUpperCase()); setVehicle(null); setResult(null) }} placeholder="Ej. 1234ABC" required /></label><button className="primary" disabled={busy}>Buscar</button></form>{vehicle && <div className="vehicle"><div><small>PLACA</small><strong>{vehicle.placa}</strong></div><div><small>PROPIETARIO</small><strong>{vehicle.nombres} {vehicle.apellidos}</strong></div><div><small>ESTADO</small><strong>{vehicle.estado}</strong></div><div><small>CAPACIDAD NOMINAL</small><strong>{vehicle.capacidad_tanque_l} L</strong></div></div>}</section>
      {user.roles.includes('OPERADOR') && <section className="card"><div className="section-head"><span className="step">02</span><h2>Datos de carga</h2></div><div className="fields"><label>Estación y manguera<select value={nozzleId} onChange={e => { setNozzleId(e.target.value); setResult(null) }}><option value="">Seleccione una manguera</option>{nozzles.map(n => <option key={n.id_manguera} value={n.id_manguera}>{n.estacion} · {n.codigo} · {n.saldo_estimado_l} L disponibles</option>)}</select></label><label>Litros<input type="number" min="0.01" step="0.01" value={liters} onChange={e => { setLiters(e.target.value); setResult(null) }} /></label><label className="checkbox"><input type="checkbox" checked={biometric} onChange={e => { setBiometric(e.target.checked); setResult(null) }} />Validación biométrica simulada aprobada</label></div><div className="actions"><button className="primary" disabled={busy || !vehicle || !nozzleId || !liters} onClick={() => load('simular')}>Simular carga</button><button className="secondary" disabled={busy || !result?.aprobada} onClick={() => { if (window.confirm(demoMode ? '¿Confirmar esta carga en la vista local?' : '¿Confirmar y registrar esta carga en Oracle?')) load('confirmar') }}>Confirmar carga</button></div><p className="hint">La capacidad nominal no mide el combustible que queda físicamente en el tanque.</p></section>}</div>{result && <section className="card result"><div className="section-head"><span className="step">✓</span><h2>{result.confirmada ? 'Carga confirmada' : 'Simulación aprobada'}</h2></div><div className="checks">{result.validaciones.map(v => <span key={v}>✓ {v}</span>)}</div><div className="total">Total estimado <strong>{Number(result.monto_total_bs).toFixed(2)} Bs</strong></div><table><thead><tr><th>Tarifa</th><th>Litros</th><th>Precio/L</th><th>Subtotal</th></tr></thead><tbody>{result.detalles.map(d => <tr key={d.tarifa_aplicada}><td>{d.tarifa_aplicada}</td><td>{d.litros}</td><td>{d.precio_unitario_bs} Bs</td><td>{d.subtotal_bs} Bs</td></tr>)}</tbody></table>{result.confirmada && <button className="text-button" onClick={() => window.print()}>Imprimir comprobante #{result.id_carga}</button>}</section>}<DataView user={user} demo={demoMode}/>{error && <div className="error" role="alert">{error}</div>}</div>}
    </main></div>
}

createRoot(document.getElementById('root')!).render(<App />)
