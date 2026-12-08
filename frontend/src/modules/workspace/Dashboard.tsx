import { useQuery } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Activity, ChartNoAxesColumn, Fuel, Gauge } from 'lucide-react'
import { api } from '../../services/api'

type Summary = { indicadores: { titulo: string; valor: number; unidad?: string }[]; serie: { fecha: string; litros: number }[] }
const icons = [Activity, Fuel, Gauge, ChartNoAxesColumn]
const numbers = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 2 })

export default function Dashboard() {
  const query = useQuery({ queryKey: ['dashboard'], queryFn: ({ signal }) => api<Summary>('/resumen', { signal }) })
  if (query.isPending) return <div className="card skeleton" role="status">Cargando indicadores…</div>
  if (query.error) return <p className="error" role="alert">{query.error.message}</p>
  return <>
    <div className="metrics">{query.data.indicadores.map(({ titulo, valor, unidad }, index) => {
      const Icon = icons[index % icons.length]
      return <article className="card metric" key={titulo}><span className="feature-icon"><Icon size={19}/></span>
        <p>{titulo}</p><strong>{numbers.format(valor)} {unidad && <small>{unidad}</small>}</strong></article>
    })}</div>
    <section className="card chart"><h2>Litros despachados por día</h2><p className="hint">Últimos siete días · Hora de Bolivia</p>
      {query.data.serie.length ? <ResponsiveContainer width="100%" height={260}>
        <BarChart data={query.data.serie} margin={{ top: 10, right: 10, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--border)"/><XAxis dataKey="fecha"/><YAxis width={45}/>
          <Tooltip formatter={value => [numbers.format(Number(value)), 'Litros']}/><Bar dataKey="litros" fill="#159781" radius={[5, 5, 0, 0]}/>
        </BarChart>
      </ResponsiveContainer> : <p className="empty">No hay cargas completadas en el período.</p>}
    </section>
  </>
}
