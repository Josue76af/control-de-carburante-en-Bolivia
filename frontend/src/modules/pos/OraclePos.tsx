import { useEffect, useState, type FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api, post } from '../../services/api'

type Match = {placa:string; marca:string; modelo:string; propietario:string; id_combustible:number}
type Nozzle = { id_combustible: number; id_manguera: number; codigo: string; estacion: string; saldo_estimado_l: number }
type Quote = {
  monto_total_bs: number; detalles: { tarifa_aplicada: string; litros: number; subtotal_bs: number }[]
}
type Reservation = Partial<Quote> & { codigo: string; vence_en: string; estado: string }
type Receipt = Quote & { codigo_operacion: string; fecha_fin: string; estacion: string; operador: string; placa: string; litros_reales: number }
const money = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export default function OraclePos({ enabled }: { enabled?: boolean }) {
  const query = useQuery({ queryKey: ['nozzles'], queryFn: () => api<Nozzle[]>('/mangueras'), enabled: !!enabled })
  const [validation,setValidation]=useState<Record<string,string>>({})
  const [lookup,setLookup] = useState('')
  const [term,setTerm] = useState('')
  const [vehicle,setVehicle] = useState<Match | null>(null)
  useEffect(()=>{const timer=setTimeout(()=>setTerm(lookup),250);return ()=>clearTimeout(timer)},[lookup])
  const matches = useQuery({queryKey:['pos-lookup',term],enabled:!!enabled && term.length>=2 && term===lookup && !vehicle,
    queryFn:({signal})=>api<Match[]>('/pos/vehiculos?q='+encodeURIComponent(term),{signal})})
  const cache = useQueryClient()
  const [input, setInput] = useState<Record<string, FormDataEntryValue> | null>(null)
  const [code, setCode] = useState(() => crypto.randomUUID())
  const [quote, setQuote] = useState<Quote | null>(null)
  const [reservation, setReservation] = useState<Reservation | null>(null)
  const [receipt, setReceipt] = useState<Receipt | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  function reset() {
    setValidation({});setLookup(''); setTerm(''); setVehicle(null); setInput(null); setQuote(null); setReservation(null); setReceipt(null); setError('')
    setCode(crypto.randomUUID())
  }

  function invalidate() {
    void cache.invalidateQueries({ queryKey: ['dashboard'] })
    for (const key of ['nozzles','quota-dashboard','tank-dashboard','records','report']) void cache.invalidateQueries({ queryKey: [key] })
  }

  async function execute(operation: () => Promise<void>) {
    setBusy(true); setError('')
    try { await operation() }
    catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  async function estimate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    await execute(async () => {
      setQuote(await post<Quote>('/pos/estimar', fields))
      setInput(fields)
    })
  }

  if (!enabled) return <p className="error" role="status">El adaptador de identificación está deshabilitado. Habilite el simulador únicamente en el entorno Oracle de demostración.</p>
  return <div className="pos">
    <p className="demo-notice">Identificación simulada · Las operaciones se registran en la base Oracle de demostración.</p>
    <div className="workspace-grid">
      {!reservation && !receipt && <section className="card"><h2>Identificación y solicitud</h2>
        <label>Buscar por placa o RFID<input value={lookup} maxLength={8} disabled={busy} onChange={e=>{setLookup(e.target.value.toUpperCase());setVehicle(null);setQuote(null);setInput(null)}}/></label>
        {!vehicle && lookup===term && matches.data?.map(v=><button className="button secondary" key={v.placa} onClick={()=>{setVehicle(v);setLookup(v.placa);setValidation({});setCode(crypto.randomUUID())}}>{v.placa} · {v.marca} {v.modelo}</button>)}
        {!vehicle && lookup===term && matches.data?.length===0 && <p>Sin coincidencias.</p>}
        {matches.error && <p role="alert">{matches.error.message}</p>}
        {vehicle && <p>{vehicle.propietario} · {vehicle.placa}</p>}
        <form key={vehicle?.placa ?? 'manual'} onSubmit={estimate} onChange={event => { const el=event.target; if (el instanceof HTMLInputElement && ['ci','placa','rfid'].includes(el.name)) setValidation(previous=>({...previous,[el.name]: el.value && !el.validity.valid ? el.title : ''})); setInput(null); setQuote(null); setCode(crypto.randomUUID()) }}>
          <label>CI del comprador<input aria-invalid={!!validation.ci} aria-describedby="ci-ayuda" name="ci" inputMode="numeric" placeholder="00000001" pattern="[0-9]{8}" title="Ocho dígitos" maxLength={8} required disabled={busy}/><small id="ci-ayuda" aria-live="polite">{validation.ci}</small></label>
          <label>Placa<input aria-invalid={!!validation.placa} aria-describedby="placa-ayuda" name="placa" defaultValue={vehicle?.placa} readOnly={!!vehicle} placeholder="0001BOL" pattern="[0-9]{4}[A-Z]{3}" title="Cuatro dígitos y tres letras" onInput={e => { e.currentTarget.value = e.currentTarget.value.toUpperCase() }} maxLength={7} required disabled={busy}/><small id="placa-ayuda" aria-live="polite">{validation.placa}</small></label>
          <label>RFID<input aria-invalid={!!validation.rfid} aria-describedby="rfid-ayuda" name="rfid" placeholder="A01B23C4" pattern="[0-9A-F]{8}" title="Ocho caracteres hexadecimales" onInput={e => { e.currentTarget.value = e.currentTarget.value.toUpperCase() }} maxLength={8} required disabled={busy}/><small id="rfid-ayuda" aria-live="polite">{validation.rfid}</small></label>
          <label>Resultado de identificación<select name="evidencia" required disabled={busy}>
            <option value="">Seleccionar resultado</option><option value="HUELLA_SIMULADA">Huella simulada aprobada</option>
            <option value="ALTERNATIVA_SIMULADA">Huella fallida · Identificación alternativa simulada</option>
            <option value="NO_VERIFICADA">Identidad sin verificar</option>
          </select></label>
          <label>Manguera asignada<select name="id_manguera" required disabled={busy || query.isPending}>
            <option value="">{query.isPending ? 'Consultando estaciones…' : 'Seleccionar manguera'}</option>
            {query.data?.filter(n=>!vehicle || n.id_combustible===vehicle.id_combustible).map(n => <option key={n.id_manguera} value={n.id_manguera}>{n.estacion} · {n.codigo} · {n.saldo_estimado_l} L</option>)}
          </select></label>
          <label>Litros solicitados<input name="litros" type="number" min="0.01" step="0.01" required disabled={busy}/></label>
          <p className="hint">La capacidad nominal se comprueba sin estimar el combustible que queda en el vehículo.</p>
          <button className="button primary" disabled={busy || !query.data?.length}>Calcular tarifa</button>
          {query.error && <p className="error" role="alert">{query.error.message}</p>}
        </form>
      </section>}
      {quote && <section className="card result">
        <h2>{receipt ? 'Carga registrada' : reservation ? 'Carga autorizada' : 'Vista previa de tarifas'}</h2>
        <p className="result-total">Bs {money.format(Number(quote.monto_total_bs))}</p>
        <div className="table-wrap"><table><thead><tr><th>Tarifa</th><th>Litros</th><th>Subtotal</th></tr></thead>
          <tbody>{quote.detalles.map(row => <tr key={row.tarifa_aplicada}><td>{row.tarifa_aplicada}</td><td>{row.litros} L</td>
            <td>Bs {money.format(Number(row.subtotal_bs))}</td></tr>)}</tbody></table></div>
        {!reservation && !receipt && input && <button className="button primary" disabled={busy} onClick={() => void execute(async () => {
          const data = await post<Reservation>('/pos/autorizar', { ...input, codigo: code })
          setReservation(data)
          if (data.detalles && data.monto_total_bs !== undefined) setQuote({ detalles: data.detalles, monto_total_bs: data.monto_total_bs })
        })}>Autorizar y reservar</button>}
        {reservation && !receipt && <form onSubmit={event => {
          event.preventDefault()
          const liters = new FormData(event.currentTarget).get('litros')
          if (!window.confirm('¿Registrar los litros realmente dispensados en Oracle?')) return
          void execute(async () => {
            const data = await post<Receipt>(`/pos/${code}/confirmar`, { litros_reales: liters })
            setReceipt(data); setQuote(data); invalidate()
          })
        }}>
          <p>Reserva {code} · vence a las {new Date(reservation.vence_en).toLocaleTimeString('es-BO', { timeZone: 'America/La_Paz' })}</p>
          <label>Litros realmente dispensados<input name="litros" type="number" min="0.01" step="0.01" max={Number(input?.litros)} required disabled={busy}/></label>
          <div className="actions"><button className="button primary" disabled={busy}>Confirmar carga</button>
            <button className="button secondary" type="button" disabled={busy} onClick={() => {
              if (!window.confirm('¿Cancelar esta reserva de carga?')) return
              void execute(async () => { await post(`/pos/${code}/cancelar`); reset(); invalidate() })
            }}>Cancelar reserva</button></div>
        </form>}
        {receipt && <>
          <p>{receipt.estacion} · {receipt.operador}</p>
          <p>{receipt.placa} · {receipt.litros_reales} L</p>
          <p>{receipt.codigo_operacion} · {receipt.fecha_fin.replace('T', ' ')}</p>
          <div className="actions"><Link className="button secondary" to={`/app/comprobantes/${encodeURIComponent(receipt.codigo_operacion)}`}>Ver comprobante</Link>
            <button className="button primary" onClick={reset}>Nueva carga</button></div>
        </>}
      </section>}
    </div>
    {error && <p className="error" role="alert">{error}</p>}
  </div>
}
