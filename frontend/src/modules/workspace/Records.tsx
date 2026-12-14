import { useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { flexRender, getCoreRowModel, getFilteredRowModel, getPaginationRowModel, getSortedRowModel, useReactTable, type SortingState, type ColumnDef } from '@tanstack/react-table'
import { ArrowDownUp, Search } from 'lucide-react'
import { Link } from 'react-router'
import { api } from '../../services/api'

import { display } from '../../services/presentacion'

type Row = Record<string, unknown>
type Page = { items: Row[]; total: number }

const labels: Record<string, string> = {
  estacion: 'Estación', codigo: 'Código', descripcion: 'Descripción', accion: 'Acción',
  categoria: 'Categoría', telefono: 'Teléfono', direccion: 'Dirección', vehiculo: 'Vehículo',
  monto_total_bs: 'Monto (Bs)', litros_reales: 'Litros despachados', fecha_fin: 'Fecha de carga',
  saldo_estimado_l: 'Saldo estimado (L)', capacidad_max_l: 'Capacidad (L)', codigo_operacion: 'Código de operación' }

export default function Records({ path, paginated = false, receipts = false, initialFilter = '', vehicleLinks = false }: { path: string; paginated?: boolean; receipts?: boolean; initialFilter?: string; vehicleLinks?:boolean }) {
  const [filter, setFilter] = useState(initialFilter)
  const [sorting,setSorting] = useState<SortingState>([])
  const [search, setSearch] = useState(initialFilter)
  const [pagination, setPagination] = useState({ pageIndex: 0, pageSize: 15 })
  useEffect(() => {
    if (!paginated) return
    const timer = window.setTimeout(() => {
      setSearch(filter)
      setPagination(current => ({ ...current, pageIndex: 0 }))
    }, 250)
    return () => window.clearTimeout(timer)
  }, [filter, paginated])
  const result = useQuery({
    queryKey: ['records', path, ...(paginated ? [pagination.pageIndex, search, sorting] : [])],
    queryFn: ({ signal }) => api<Row[] | Row | Page>(paginated
      ? `${path}${path.includes('?')?'&':'?'}pagina=${pagination.pageIndex + 1}&limite=${pagination.pageSize}&buscar=${encodeURIComponent(search)}&ordenar=${encodeURIComponent(sorting[0]?.id ?? '')}&direccion=${sorting[0]?.desc ? 'desc' : 'asc'}`
      : path, { signal }),
  })
  const serverPage = paginated ? result.data as Page | undefined : undefined
  const data = useMemo(() => serverPage?.items ?? (Array.isArray(result.data) ? result.data : result.data && !paginated ? [result.data] : []),
    [result.data, serverPage, paginated])
  const columns = useMemo<ColumnDef<Row>[]>(() => Object.keys(data[0] ?? {}).filter(key => !key.startsWith('id_')).map(key => ({
    id: key, accessorFn: row => row[key], header: labels[key] ?? key.replace(/_/g, ' '),
    cell: value => {
      const content = display(value.getValue())
      if (key==='placa' && vehicleLinks && /^[0-9]{4}[A-Z]{3}$/.test(content)) {
        return <Link to={'/app/ficha/'+encodeURIComponent(content)}>{content}</Link>
      }
      return receipts && key === 'codigo_operacion' && typeof value.getValue() === 'string'
        ? <Link className="back-link" to={`/app/comprobantes/${encodeURIComponent(content)}`}>{content}</Link>
        : content
    },
  })), [data, receipts, vehicleLinks])
  const table = useReactTable({
    data, columns, state: { pagination, sorting, globalFilter: paginated ? '' : filter },
    onPaginationChange: setPagination,
    manualSorting: paginated, onSortingChange: update=>{setSorting(update);setPagination(p=>({...p,pageIndex:0}))}, manualFiltering: paginated, manualPagination: paginated, enableSorting: true,
    pageCount: paginated ? Math.ceil((serverPage?.total ?? 0) / pagination.pageSize) : undefined,
    getCoreRowModel: getCoreRowModel(), getPaginationRowModel: getPaginationRowModel(),
    getFilteredRowModel: getFilteredRowModel(), getSortedRowModel: getSortedRowModel(),
  })

  function exportPage() {
    const columns=table.getVisibleLeafColumns()
    const csv=(value:unknown)=>{
      let str=display(value)
      if(typeof value==='string' && /^[=+@-]/.test(str.trimStart())) str="'"+str
      return '"'+str.replace(/"/g,'""')+'"'
    }
    const entries=[columns.map(c=>labels[c.id] ?? c.id),...table.getRowModel().rows.map(r=>columns.map(c=>r.original[c.id]))]
    const file=new Blob(['\uFEFF'+entries.map(r=>r.map(csv).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'})
    const url=URL.createObjectURL(file), a=document.createElement('a')
    a.href=url; a.download='SIGES-registros-pagina-'+(pagination.pageIndex+1)+'.csv'; a.click()
    window.setTimeout(()=>URL.revokeObjectURL(url),1000)
  }

  return <section className="card data-panel">
    <button type="button" className="button secondary" onClick={exportPage} disabled={!data.length}>Exportar página CSV</button>
    <details><summary>Columnas visibles</summary>{table.getAllLeafColumns().map(col=><label key={col.id}><input type="checkbox" checked={col.getIsVisible()} disabled={col.getIsVisible() && table.getVisibleLeafColumns().length===1} onChange={col.getToggleVisibilityHandler()}/>{labels[col.id] ?? col.id.replace(/_/g,' ')}</label>)}</details>
    <label className="table-search">Buscar en resultados<span><Search size={17}/><input value={filter} onChange={event => {
      setFilter(event.target.value)
      if (!paginated) setPagination(current => ({ ...current, pageIndex: 0 }))
    }}/></span></label>
    {result.isPending && <div className="skeleton" role="status">Consultando datos…</div>}
    {result.error && <p className="error" role="alert">{result.error.message}</p>}
    {!result.isPending && !result.error && (table.getRowModel().rows.length === 0
      ? <p className="empty">No hay registros para esta consulta.</p> : <>
        <div className="table-wrap"><table><thead>{table.getHeaderGroups().map(group => <tr key={group.id}>
          {group.headers.map(header => <th key={header.id}>
            {header.column.getCanSort() ? <button type="button" onClick={header.column.getToggleSortingHandler()}>
              {flexRender(header.column.columnDef.header, header.getContext())} <ArrowDownUp size={13}/>
            </button> : flexRender(header.column.columnDef.header, header.getContext())}
          </th>)}</tr>)}</thead>
          <tbody>{table.getRowModel().rows.map(row => <tr key={row.id}>{row.getVisibleCells().map(cell => <td key={cell.id}>
            {flexRender(cell.column.columnDef.cell, cell.getContext())}
          </td>)}</tr>)}</tbody></table></div>
        <div className="pagination"><span>{serverPage?.total ?? table.getFilteredRowModel().rows.length} registros</span>
          <button disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()}>Anterior</button>
          <span>{pagination.pageIndex + 1} / {table.getPageCount()}</span>
          <button disabled={!table.getCanNextPage()} onClick={() => table.nextPage()}>Siguiente</button>
        </div>
      </>)}
  </section>
}
