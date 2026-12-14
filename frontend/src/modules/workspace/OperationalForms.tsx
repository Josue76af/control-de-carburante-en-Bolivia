import { useState, type FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, post } from '../../services/api'

type Mode = 'recepcion' | 'medicion' | 'reclamo' | 'resolver-reclamo' | 'resolver-alerta'
type Options = {
  tanques: { id_tanque: number; codigo: string; estacion: string; id_combustible: number }[]
  lotes: { id_lote: number; codigo_lote: string; proveedor: string; id_combustible: number }[]
}
type Stations = { items: { id_estacion: number; nombre: string; departamento: string }[] }
const labels: Record<Mode, string> = {
  recepcion: 'Registrar recepción', medicion: 'Registrar medición', reclamo: 'Registrar reclamo',
  'resolver-reclamo': 'Responder reclamo', 'resolver-alerta': 'Revisar alerta',
}

export default function OperationalForms({ modes }: { modes: Mode[] }) {
  const [mode, setMode] = useState<Mode | null>(null)
  const [tank, setTank] = useState('')
  const [stationFilter, setStationFilter] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const cache = useQueryClient()
  const inventory = mode === 'recepcion' || mode === 'medicion'
  const options = useQuery({ queryKey: ['inventory-options'], queryFn: ({ signal }) => api<Options>('/inventario/opciones', { signal }), enabled: inventory })
  const stations = useQuery({
    queryKey: ['claim-stations', stationFilter],
    queryFn: ({ signal }) => api<Stations>(`/estaciones?limite=100&buscar=${encodeURIComponent(stationFilter)}`, { signal }),
    enabled: mode === 'reclamo',
  })
  const fuel = options.data?.tanques.find(row => row.id_tanque === Number(tank))?.id_combustible
  const lookupError = inventory ? options.error : mode === 'reclamo' ? stations.error : null

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const values = Object.fromEntries(form)
    setBusy(true); setError(''); setMessage('')
    try {
      if (mode === 'recepcion') {
        const result = await post<{ id_recepcion: number }>('/inventario/recepciones', values)
        setMessage(`Recepción ${result.id_recepcion} registrada.`)
      } else if (mode === 'medicion') {
        const result = await post<{ id_medicion: number; diferencia_l: string; alerta: boolean }>('/inventario/mediciones', values)
        setMessage(`Medición ${result.id_medicion} registrada. Diferencia de ${result.diferencia_l} L.${result.alerta ? ' Se generó una alerta.' : ''}`)
      } else if (mode === 'reclamo') {
        const result = await post<{ id_reclamo: number }>('/reclamos', values)
        setMessage(`Reclamo ${result.id_reclamo} abierto.`)
      } else if (mode) {
        const collection = mode === 'resolver-alerta' ? 'alertas' : 'reclamos'
        await post(`/${collection}/${encodeURIComponent(String(values.numero))}/estado`, { estado: values.estado, motivo: values.motivo })
        setMessage('Estado actualizado.')
      }
      setMode(null); setTank('')
      await Promise.all([cache.invalidateQueries({ queryKey: ['records'] }), cache.invalidateQueries({ queryKey: ['dashboard'] })])
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  return <section className="card record-actions">
    <div className="actions">{modes.map(item => <button key={item} type="button" className="button secondary" disabled={busy}
      aria-expanded={mode === item} onClick={() => {
        setMode(mode === item ? null : item); setTank(''); setMessage(''); setError('')
      }}>{labels[item]}</button>)}</div>
    {message && <p role="status" className="demo-notice">{message}</p>}
    {mode && <form onSubmit={submit} key={mode}>
      {inventory && <label>Tanque<select name="id_tanque" required value={tank} onChange={e => setTank(e.target.value)}>
        <option value="">{options.isPending ? 'Consultando tanques…' : 'Seleccionar tanque'}</option>
        {options.data?.tanques.map(item => <option key={item.id_tanque} value={item.id_tanque}>{item.estacion} · {item.codigo}</option>)}
      </select></label>}
      {mode === 'recepcion' && <>
        <label>Lote<select name="id_lote" key={tank} required disabled={!tank}><option value="">Seleccionar lote compatible</option>
          {options.data?.lotes.filter(item => item.id_combustible === fuel).map(item =>
            <option key={item.id_lote} value={item.id_lote}>{item.codigo_lote} · {item.proveedor}</option>)}</select></label>
        <label>Litros recibidos<input name="litros" type="number" min="0.01" step="0.01" required/></label>
        <label>Documento de recepción<input name="documento" maxLength={80} required/></label>
      </>}
      {mode === 'medicion' && <>
        <label>Saldo físico en litros<input name="saldo_fisico_l" type="number" min="0" step="0.01" required/></label>
        <label>Observaciones<input name="observaciones" maxLength={250}/></label>
      </>}
      {mode === 'reclamo' && <>
        <label>Buscar estación<input value={stationFilter} maxLength={80} onChange={e => setStationFilter(e.target.value)}/></label>
        <label>Estación<select name="id_estacion" required key={stationFilter}>
          <option value="">{stations.isPending ? 'Consultando estaciones…' : 'Seleccionar estación'}</option>
          {stations.data?.items.map(item => <option key={item.id_estacion} value={item.id_estacion}>{item.nombre} · {item.departamento}</option>)}
        </select></label>
        <label>Código de operación (opcional)<input name="codigo_operacion" maxLength={80}/></label>
        <label>Motivo<select name="tipo"><option value="CUPO">Cupo</option><option value="CARGA">Carga</option>
          <option value="ATENCION">Atención</option><option value="OTRO">Otro</option></select></label>
        <label>Descripción<textarea name="descripcion" minLength={10} maxLength={1000} rows={4} required/></label>
      </>}
      {(mode === 'resolver-reclamo' || mode === 'resolver-alerta') && <>
        <label>Número de {mode === 'resolver-reclamo' ? 'reclamo' : 'alerta'}<input name="numero" type="number" min="1" step="1" required/></label>
        <label>Nuevo estado<select name="estado">
          <option value="EN_REVISION">En revisión</option>
          {mode === 'resolver-reclamo' ? <><option value="RESUELTO">Resuelto</option><option value="RECHAZADO">Rechazado</option></>
            : <><option value="RESUELTA">Resuelta</option><option value="DESCARTADA">Descartada</option></>}
        </select></label>
        <label>{mode === 'resolver-reclamo' ? 'Respuesta al propietario' : 'Observación'}<textarea name="motivo" minLength={5} maxLength={500} rows={3} required/></label>
      </>}
      <div className="actions"><button className="button primary" disabled={busy || !!lookupError}>Guardar</button>
        <button type="button" className="button secondary" disabled={busy} onClick={() => { setMode(null); setError('') }}>Cancelar</button></div>
      {lookupError && <p className="error" role="alert">{lookupError.message}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </form>}
  </section>
}
