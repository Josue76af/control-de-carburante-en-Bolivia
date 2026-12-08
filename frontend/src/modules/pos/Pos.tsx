import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Fuel, Search } from 'lucide-react'
import { api, post, type Config } from '../../services/api'

type Vehicle = { placa: string; nombres: string; apellidos: string; estado: string; capacidad_tanque_l: number }
type Nozzle = { id_manguera: number; codigo: string; estacion: string; saldo_estimado_l: number }
type Result = { aprobada?: boolean; confirmada?: boolean; monto_total_bs: number; detalles: {
  tarifa_aplicada: string; litros: number; precio_unitario_bs: number; subtotal_bs: number
}[]; validaciones: string[]; id_carga?: number }
type Example = { placa: string; escenario: string }

export default function Pos({ config }: { config: Config }) {
  const demo = config.mode === 'demo'
  const client = useQueryClient()
  const nozzles = useQuery({ queryKey: ['nozzles'], queryFn: () => api<Nozzle[]>('/mangueras') })
  const examples = useQuery({ queryKey: ['examples'], queryFn: () => api<Example[]>('/demo/examples'), enabled: demo })
  const [plate, setPlate] = useState('')
  const [vehicle, setVehicle] = useState<Vehicle | null>(null)
  const [nozzleId, setNozzleId] = useState('')
  const [liters, setLiters] = useState('')
  const [biometric, setBiometric] = useState(false)
  const [code, setCode] = useState(() => crypto.randomUUID())
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const simulator = demo || config.biometria_simulada
  const selectedNozzle = nozzleId || (nozzles.data?.length === 1 ? String(nozzles.data[0].id_manguera) : '')

  function clearQuote() {
    setResult(null); setCode(crypto.randomUUID()); setError('')
  }

  async function load(mode: 'simular' | 'confirmar') {
    setBusy(true); setError('')
    try {
      const data = await post<Result>(`/cargas/${mode}`, {
        placa: plate.trim(), id_manguera: Number(selectedNozzle), litros: liters,
        biometria_simulada: biometric, codigo_operacion: code,
      })
      setResult(data)
      if (data.confirmada) {
        await Promise.all([client.invalidateQueries({ queryKey: ['nozzles'] }), client.invalidateQueries({ queryKey: ['dashboard'] })])
      }
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  return <div className="pos">
    {!!examples.data?.length && <div className="examples">{examples.data.map(item => <button type="button" key={item.placa} disabled={busy}
      onClick={() => { setPlate(item.placa); setVehicle(null); clearQuote() }}><strong>{item.placa}</strong>{item.escenario}</button>)}</div>}
    <div className="workspace-grid">
      <section className="card"><h2><Search size={20}/> Identificar vehículo</h2>
        <form className="inline-form" onSubmit={async event => {
          event.preventDefault(); setBusy(true); clearQuote()
          try { setVehicle(await api<Vehicle>(`/vehiculos/${encodeURIComponent(plate.trim())}`)) }
          catch (reason) { setVehicle(null); setError((reason as Error).message) }
          finally { setBusy(false) }
        }}>
          <label>Placa<input value={plate} maxLength={15} disabled={busy} onChange={e => {
            setPlate(e.target.value.toUpperCase()); setVehicle(null); clearQuote()
          }} placeholder={demo ? 'SIM-0001' : 'Ingrese la placa'} required/></label>
          <button className="button primary" disabled={busy}>Buscar</button>
        </form>
        {vehicle && <dl className="pos-vehicle"><div><dt>Placa</dt><dd>{vehicle.placa}</dd></div>
          <div><dt>Propietario</dt><dd>{vehicle.nombres} {vehicle.apellidos}</dd></div>
          <div><dt>Estado</dt><dd>{vehicle.estado}</dd></div>
          <div><dt>Capacidad nominal</dt><dd>{vehicle.capacidad_tanque_l} L</dd></div></dl>}
      </section>
      <section className="card"><h2><Fuel size={20}/> Datos de la carga</h2>
        <form onSubmit={e => { e.preventDefault(); void load('simular') }}>
          <label>Estación y manguera<select value={selectedNozzle} required disabled={busy || nozzles.isPending}
            onChange={e => { setNozzleId(e.target.value); clearQuote() }}><option value="">{nozzles.isPending ? 'Consultando…' : 'Seleccione una manguera'}</option>
            {nozzles.data?.map(n => <option key={n.id_manguera} value={n.id_manguera}>{n.estacion} · {n.codigo} · {n.saldo_estimado_l} L</option>)}
          </select></label>
          {nozzles.error && <p className="error" role="alert">{nozzles.error.message}</p>}
          <label>Litros solicitados<input type="number" min="0.01" step="0.01" value={liters} disabled={busy} required
            onChange={e => { setLiters(e.target.value); clearQuote() }}/></label>
          {simulator ? <label className="checkbox"><input type="checkbox" checked={biometric} disabled={busy}
            onChange={e => { setBiometric(e.target.checked); clearQuote() }}/> Biometría simulada aprobada</label>
            : <p className="hint">No hay un lector biométrico configurado.</p>}
          <div className="actions"><button className="button primary" disabled={busy || !vehicle || !simulator || !!result?.confirmada}>Simular carga</button>
            {demo && <button type="button" className="button secondary" disabled={busy || !result?.aprobada || !!result.confirmada}
              onClick={() => { if (window.confirm('¿Confirmar la carga en la demostración local?')) void load('confirmar') }}>Confirmar carga</button>}
          </div>
        </form>
      </section>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {result && <section className="card result"><h2><Check size={21}/>{result.confirmada ? 'Carga confirmada' : 'Simulación aprobada'}</h2>
      <p>{result.validaciones.join(' · ')}</p><strong className="result-total">Bs {Number(result.monto_total_bs).toFixed(2)}</strong>
      <div className="table-wrap"><table><thead><tr><th>Tarifa</th><th>Litros</th><th>Precio/L</th><th>Subtotal</th></tr></thead><tbody>
        {result.detalles.map(d => <tr key={d.tarifa_aplicada}><td>{d.tarifa_aplicada}</td><td>{d.litros}</td><td>{d.precio_unitario_bs} Bs</td><td>{d.subtotal_bs} Bs</td></tr>)}
      </tbody></table></div>
      {result.confirmada && <button className="button secondary" onClick={() => window.print()}>Imprimir comprobante #{result.id_carga}</button>}
    </section>}
  </div>
}
