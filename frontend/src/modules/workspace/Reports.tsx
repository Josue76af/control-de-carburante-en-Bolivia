import { display } from '../../services/presentacion'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { api } from '../../services/api'

type Catalog = { id: string; titulo: string }[]
type Report = { titulo: string; desde: string; hasta: string; total: number; columnas: string[]; items: Record<string, string | number | null>[] }
const limit = 20

export default function Reports() {
  const catalog = useQuery({ queryKey: ['report-catalog'], queryFn: () => api<Catalog>('/reportes') })
  const [type, setType] = useState(() => new URLSearchParams(location.search).get('tipo') ?? '')
  const [range, setRange] = useState({ desde: '', hasta: '', placa: '' })
  const [page, setPage] = useState(1)
  const [error, setError] = useState('')
  const [downloading, setDownloading] = useState(false)
  const current = catalog.data?.find(item => item.id === type)?.id || catalog.data?.[0]?.id || ''
  const filters = new URLSearchParams(Object.entries(range).filter(([, value]) => value !== ''))
  if (current !== 'vehiculos') filters.delete('placa')
  const query = useQuery({
    queryKey: ['report', current, filters.toString(), page],
    queryFn: ({ signal }) => api<Report>(`/reportes/${current}?${new URLSearchParams({
      ...Object.fromEntries(filters), pagina: String(page), limite: String(limit),
    })}`, { signal }),
    enabled: !!current,
  })

  async function download(format: string) {
    setError(''); setDownloading(true)
    try {
      const response = await fetch(`/api/v1/reportes/${current}/exportar?${new URLSearchParams({
        ...Object.fromEntries(filters), formato: format,
      })}`)
      if (!response.ok) {
        const body = await response.json().catch(() => null)
        throw new Error(typeof body?.detail === 'string' ? body.detail : 'No se pudo exportar el reporte.')
      }
      const url = URL.createObjectURL(await response.blob())
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `siges-${current}.${format}`
      document.body.append(anchor)
      anchor.click()
      anchor.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (reason) { setError((reason as Error).message) }
    finally { setDownloading(false) }
  }

  if (catalog.isPending) return <p className="skeleton" role="status">Consultando reportes…</p>
  if (catalog.error) return <p className="error" role="alert">{catalog.error.message}</p>
  if (!current) return <p className="empty">No hay reportes disponibles para este perfil.</p>
  return <section className="card">
    <form className="report-filters" onSubmit={event => {
      event.preventDefault()
      const form = new FormData(event.currentTarget)
      setRange({ desde: String(form.get('desde')), hasta: String(form.get('hasta')), placa: String(form.get('placa') ?? '') })
      setPage(1)
    }}>
      <label>Reporte<select value={current} onChange={event => { setType(event.target.value); setPage(1) }}>
        {catalog.data?.map(item => <option key={item.id} value={item.id}>{item.titulo}</option>)}</select></label>
      <label>Desde<input name="desde" type="date" /></label><label>Hasta<input name="hasta" type="date" /></label>
      {current === 'vehiculos' && <label>Placa<input name="placa" maxLength={15}/></label>}
      <button className="button primary">Aplicar filtros</button>
    </form>
    {query.isPending && <p className="skeleton" role="status">Cargando reporte…</p>}
    {query.error && <p className="error" role="alert">{query.error.message}</p>}
    {query.data && <>
      <h2>{query.data.titulo}</h2><p className="hint">{display(query.data.desde)} a {display(query.data.hasta)} · Hora de Bolivia · Según permisos del perfil</p>
      <div className="actions">{['csv', 'xlsx', 'pdf'].map(format => <button className="button secondary" type="button" key={format}
        disabled={downloading} onClick={() => void download(format)}><Download size={16}/> {format.toUpperCase()}</button>)}</div>
      {query.data.items.length ? <div className="table-wrap"><table>
        <thead><tr>{query.data.columnas.map(key => <th key={key}>{key.replace(/_/g, ' ')}</th>)}</tr></thead>
        <tbody>{query.data.items.map((row, index) => <tr key={index}>{query.data.columnas.map(key => <td key={key}>{display(row[key])}</td>)}</tr>)}</tbody>
      </table></div> : <p className="empty">Sin resultados para el período.</p>}
      <div className="pagination"><span>{query.data.total} registros</span>
        <button disabled={page <= 1} onClick={() => setPage(page - 1)}>Anterior</button><span>Página {page}</span>
        <button disabled={page * limit >= query.data.total} onClick={() => setPage(page + 1)}>Siguiente</button>
      </div>
    </>}
    {error && <p className="error" role="alert">{error}</p>}
  </section>
}
