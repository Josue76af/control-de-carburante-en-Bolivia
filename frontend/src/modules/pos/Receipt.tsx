import { display } from '../../services/presentacion'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { api } from '../../services/api'

type Receipt = {
  fecha_fin: string; estacion: string; operador: string; placa: string; litros_reales: number;
  monto_total_bs: number; detalles: { tarifa_aplicada: string; litros: number; precio_unitario_bs: number; subtotal_bs: number }[]
}

export default function Receipt() {
  const { codigo } = useParams()
  const path = `/pos/comprobantes/${encodeURIComponent(codigo ?? '')}`
  const { data, isPending, error } = useQuery({ queryKey: ['receipt', codigo], queryFn: ({ signal }) => api<Receipt>(path, { signal }) })
  if (isPending) return <p className="skeleton" role="status">Buscando comprobante…</p>
  if (error) return <p className="error" role="alert">{error.message}</p>
  return <section className="card result">
    <h2>Comprobante de abastecimiento</h2>
    <p>{codigo} · {display(data.fecha_fin)}</p>
    <p>{data.estacion} · {data.operador}</p><p>{data.placa} · {data.litros_reales} L</p>
    <div className="table-wrap"><table><thead><tr><th>Tarifa</th><th>Litros</th><th>Precio/litro</th><th>Subtotal</th></tr></thead><tbody>
      {data.detalles.map(row => <tr key={row.tarifa_aplicada}><td>{row.tarifa_aplicada}</td><td>{row.litros}</td>
        <td>Bs {row.precio_unitario_bs}</td><td>Bs {row.subtotal_bs}</td></tr>)}
    </tbody></table></div>
    <p className="result-total">Bs {Number(data.monto_total_bs).toFixed(2)}</p>
    <div className="actions"><a className="button primary" href={`/api/v1${path}/pdf`}>Descargar PDF</a>
      <Link to="/app" className="button secondary">Volver al panel</Link></div>
  </section>
}
