import { useState, type FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, post } from '../../services/api'

type Catalog = {
  combustibles: { id_combustible: number; nombre: string }[]
  politicas: { id_politica: number; litros_semanales: number; max_vehiculos: number; vigencia_desde: string; vigencia_hasta: string | null }[]
  precios: { combustible: string; tarifa: string; precio_litro: number; vigencia_desde: string; vigencia_hasta: string | null }[]
}
type Station = Record<string, string | number | null>
const departments = ['Chuquisaca', 'La Paz', 'Cochabamba', 'Oruro', 'Potosí', 'Tarija', 'Santa Cruz', 'Beni', 'Pando']
const stationStates = ['ACTIVA', 'INACTIVA', 'MANTENIMIENTO', 'SUSPENDIDA', 'BLOQUEADA']
const base = '/administracion'

function day(value: string | null) {
  return value ? value.slice(0, 10) : 'Abierta'
}

export function StationAdmin() {
  const [open, setOpen] = useState(false)
  const [record, setRecord] = useState<Station | null>(null)
  const [search, setSearch] = useState('')
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState({ error: false, text: '' })
  const cache = useQueryClient()

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    if (!window.confirm('¿Guardar los datos de la estación?')) return
    setBusy(true)
    try {
      await post(record ? `${base}/estaciones/${encodeURIComponent(String(record.codigo))}` : `${base}/estaciones`, fields)
      setOpen(false); setRecord(null)
      setFeedback({ error: false, text: 'Estación guardada.' })
      await cache.invalidateQueries({ queryKey: ['records', '/estaciones'] })
    } catch (reason) { setFeedback({ error: true, text: (reason as Error).message }) }
    finally { setBusy(false) }
  }

  return <section className="card record-actions">
    <div className="actions">
      <button type="button" className="button secondary" onClick={() => {
        setOpen(true); setRecord(null); setFeedback({ error: false, text: '' })
      }} disabled={busy}>Nueva estación</button>
      <form className="station-lookup" onSubmit={async event => {
        event.preventDefault(); setBusy(true)
        try {
          setRecord(await api<Station>(`${base}/estaciones/${encodeURIComponent(search.trim())}`))
          setOpen(true); setFeedback({ error: false, text: '' })
        } catch (reason) { setFeedback({ error: true, text: (reason as Error).message }) }
        finally { setBusy(false) }
      }}>
        <label>Código de estación<input value={search} maxLength={30} required onChange={e => setSearch(e.target.value)} /></label>
        <button className="button secondary" disabled={busy}>Editar estación</button>
      </form>
    </div>
    {open && <form onSubmit={save} key={String(record?.codigo ?? 'nueva')}>
      <label>Código<input name="codigo" defaultValue={record?.codigo ?? ''} readOnly={!!record} maxLength={30} required /></label>
      <label>Nombre<input name="nombre" defaultValue={record?.nombre ?? ''} maxLength={100} required /></label>
      <label>Departamento<select name="departamento" defaultValue={record?.departamento ?? ''} required>
        <option value="">Seleccionar departamento</option>{departments.map(item => <option key={item}>{item}</option>)}
      </select></label>
      <label>Municipio<input name="municipio" defaultValue={record?.municipio ?? ''} maxLength={80} required /></label>
      <label>Dirección<input name="direccion" defaultValue={record?.direccion ?? ''} maxLength={250} /></label>
      <label>Latitud<input name="latitud" type="number" min="-90" max="90" step="0.0000001" defaultValue={record?.latitud ?? ''} required /></label>
      <label>Longitud<input name="longitud" type="number" min="-180" max="180" step="0.0000001" defaultValue={record?.longitud ?? ''} required /></label>
      <label>Estado<select name="estado" defaultValue={record?.estado ?? 'ACTIVA'}>
        {stationStates.map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Responsable<input name="responsable" defaultValue={record?.responsable ?? ''} maxLength={150}/></label>
      <label>Horario<input name="horario" defaultValue={record?.horario ?? ''} maxLength={100}/></label>
      <label>Teléfono<input name="telefono" type="tel" defaultValue={record?.telefono ?? ''} maxLength={25}/></label>
      <label>Correo<input name="correo" type="email" defaultValue={record?.correo ?? ''} maxLength={254}/></label>
      <div className="actions"><button className="button primary" disabled={busy}>Guardar estación</button>
        <button className="button secondary" type="button" disabled={busy} onClick={() => setOpen(false)}>Cancelar</button></div>
    </form>}
    {feedback.text && <p role={feedback.error ? 'alert' : 'status'} className={feedback.error ? 'error' : 'demo-notice'}>{feedback.text}</p>}
  </section>
}

export default function NationalAdmin() {
  const catalog = useQuery({ queryKey: ['catalogs'], queryFn: () => api<Catalog>(`${base}/catalogos`) })
  const client = useQueryClient()
  const [result, setResult] = useState({ error: false, text: '' })
  const [busy, setBusy] = useState(false)

  async function save(event: FormEvent<HTMLFormElement>, kind: string) {
    event.preventDefault()
    if (!window.confirm('¿Guardar la nueva vigencia? Las operaciones previas conservarán sus valores.')) return
    const form = event.currentTarget
    const fields = Object.fromEntries(new FormData(form))
    setBusy(true); setResult({ error: false, text: '' })
    try {
      await post(`${base}/${kind}`, fields)
      form.reset()
      setResult({ error: false, text: 'Vigencia registrada.' })
      await client.invalidateQueries({ queryKey: ['catalogs'] })
    } catch (reason) { setResult({ error: true, text: (reason as Error).message }) }
    finally { setBusy(false) }
  }

  if (catalog.isPending) return <p className="skeleton" role="status">Consultando catálogos…</p>
  if (catalog.error) return <p className="error" role="alert">{catalog.error.message}</p>
  return <>
    <div className="workspace-grid">
      <section className="card"><h2>Nueva política de subvención</h2>
        <form onSubmit={event => void save(event, 'politicas')}>
          <label>Litros semanales<input name="litros_semanales" type="number" min=".01" step=".01" required/></label>
          <label>Máximo de vehículos<input name="max_vehiculos" type="number" min="1" max="999" step="1" required/></label>
          <label>Inicio de vigencia<input name="vigencia_desde" type="date" required/></label>
          <label>Motivo<textarea name="motivo" minLength={5} maxLength={250} required /></label>
          <button className="button primary" disabled={busy}>Guardar política</button>
        </form>
      </section>
      <section className="card"><h2>Nuevo precio nacional</h2>
        <form onSubmit={event => void save(event, 'precios')}>
          <label>Combustible<select name="id_combustible" required>{catalog.data.combustibles.map(item =>
            <option key={item.id_combustible} value={item.id_combustible}>{item.nombre}</option>)}</select></label>
          <label>Tarifa<select name="tarifa"><option value="SUBVENCIONADO">Subvencionada</option><option value="INTERNACIONAL">Internacional</option></select></label>
          <label>Bolivianos por litro<input name="precio_litro" type="number" min=".01" step=".01" required/></label>
          <label>Inicio de vigencia<input name="vigencia_desde" type="date" required/></label>
          <button className="button primary" disabled={busy}>Guardar precio</button>
        </form>
      </section>
    </div>
    {result.text && <p role={result.error ? 'alert' : 'status'} className={result.error ? 'error' : 'demo-notice'}>{result.text}</p>}
    <div className="workspace-grid catalog-history">
      <section className="card"><h2>Historial de políticas</h2><div className="table-wrap"><table>
        <thead><tr><th>Desde</th><th>Hasta</th><th>Litros</th><th>Vehículos</th></tr></thead><tbody>
        {catalog.data.politicas.map(item => <tr key={item.id_politica}><td>{day(item.vigencia_desde)}</td><td>{day(item.vigencia_hasta)}</td>
          <td>{item.litros_semanales}</td><td>{item.max_vehiculos}</td></tr>)}</tbody>
      </table></div></section>
      <section className="card"><h2>Historial de precios</h2><div className="table-wrap"><table>
        <thead><tr><th>Combustible</th><th>Tarifa</th><th>Bs/L</th><th>Desde</th><th>Hasta</th></tr></thead><tbody>
        {catalog.data.precios.map(item => <tr key={item.combustible + item.tarifa + item.vigencia_desde}><td>{item.combustible}</td>
          <td>{item.tarifa}</td><td>{item.precio_litro}</td><td>{day(item.vigencia_desde)}</td><td>{day(item.vigencia_hasta)}</td></tr>)}</tbody>
      </table></div></section>
    </div>
  </>
}
