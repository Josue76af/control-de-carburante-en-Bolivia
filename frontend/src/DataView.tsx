import { useEffect, useMemo, useState } from 'react'

type User = { roles: string[] }
type DataRow = Record<string, unknown>

const sections = [
  { label: 'Mis vehículos', path: '/propietario/vehiculos', roles: ['PROPIETARIO'] },
  { label: 'Mi cupo', path: '/propietario/cupo', roles: ['PROPIETARIO'] },
  { label: 'Mi historial', path: '/propietario/historial', roles: ['PROPIETARIO'] },
  { label: 'Estaciones', path: '/estaciones', roles: ['OPERADOR', 'ADMIN_ESTACION', 'SUPERVISOR', 'ADMIN_CENTRAL', 'AUDITOR'] },
  { label: 'Inventario', path: '/inventario', roles: ['ADMIN_ESTACION', 'ADMIN_CENTRAL', 'AUDITOR'] },
  { label: 'Alertas', path: '/alertas', roles: ['PROPIETARIO', 'SUPERVISOR', 'ADMIN_CENTRAL', 'AUDITOR'] },
  { label: 'Auditoría', path: '/auditoria', roles: ['AUDITOR', 'ADMIN_CENTRAL'] },
]

function format(value: unknown) {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

export default function DataView({ user, demo }: { user: User; demo: boolean }) {
  const available = sections.filter(section => section.roles.some(role => user.roles.includes(role)))
  const [selected, setSelected] = useState(available[0]?.path ?? '')
  const [data, setData] = useState<DataRow[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [sortKey, setSortKey] = useState('')
  const [descending, setDescending] = useState(false)
  const [page, setPage] = useState(0)

  useEffect(() => {
    if (!selected) return
    const controller = new AbortController()
    setLoading(true)
    setError('')
    fetch(`/api${selected}`, { credentials: 'include', signal: controller.signal })
      .then(async response => {
        const result = await response.json()
        if (!response.ok) throw new Error(result.detail || 'No se pudo consultar Oracle')
        setData(Array.isArray(result) ? result : [result])
      })
      .catch(reason => { if (reason.name !== 'AbortError') setError(reason.message) })
      .finally(() => setLoading(false))
    return () => controller.abort()
  }, [selected])

  const columns = Object.keys(data[0] ?? {})
  const filtered = useMemo(() => data
    .filter(row => Object.values(row).some(value => format(value).toLowerCase().includes(search.toLowerCase())))
    .sort((first, second) => {
      const comparison = format(first[sortKey]).localeCompare(format(second[sortKey]), 'es', { numeric: true })
      return descending ? -comparison : comparison
    }), [data, search, sortKey, descending])
  const pageCount = Math.max(1, Math.ceil(filtered.length / 10))
  const visible = filtered.slice(page * 10, page * 10 + 10)

  return <section className="card data-panel">
    <div className="section-head"><span className="step">▦</span><h2>{demo ? 'Datos de demostración' : 'Consultas de Oracle'}</h2></div>
    <div className="tabs">{available.map(section => <button
      key={section.path}
      className={selected === section.path ? 'active' : ''}
      onClick={() => { setSelected(section.path); setPage(0); setSearch('') }}
    >{section.label}</button>)}</div>
    {loading && <p className="hint" role="status">Consultando datos…</p>}
    {error && <div className="error" role="alert">{error}</div>}
    {!loading && !error && <>
      <label className="table-search">Buscar en resultados<input value={search} onChange={event => { setSearch(event.target.value); setPage(0) }} /></label>
      {filtered.length === 0 ? <p className="empty">No hay registros para esta consulta.</p> : <>
        <div className="table-wrap"><table><thead><tr>{columns.map(column => <th key={column}><button onClick={() => { setDescending(sortKey === column ? !descending : false); setSortKey(column) }}>{column.replace(/_/g, ' ')} {sortKey === column ? (descending ? '↓' : '↑') : ''}</button></th>)}</tr></thead>
          <tbody>{visible.map((row, index) => <tr key={index}>{columns.map(column => <td key={column}>{format(row[column])}</td>)}</tr>)}</tbody></table></div>
        <div className="pagination"><span>{filtered.length} registros</span><button disabled={page === 0} onClick={() => setPage(page - 1)}>Anterior</button><span>{page + 1} / {pageCount}</span><button disabled={page + 1 >= pageCount} onClick={() => setPage(page + 1)}>Siguiente</button></div>
      </>}
    </>}
  </section>
}
