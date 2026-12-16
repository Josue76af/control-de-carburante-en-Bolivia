import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api } from '../../services/api'
import { display } from '../../services/presentacion'

type Station = {id_estacion:number; nombre:string; codigo:string}
type Metric = {
  id:string; numero:number; titulo:string; valor:number|null; unidad:string; aviso?:string
  grupos?:{categoria:string; litros:number}[]
}
type Summary = {desde:string; hasta:string; items:Metric[]}
const groups = ['Propietarios y subvención','Estaciones e inventario','Fiscalización']
export const historical = {desde:'2025-01-01',hasta:'2025-07-31'}

export function StationFilter({value, onChange}: {value:string; onChange:(value:string)=>void}) {
  const [page,setPage] = useState(1)
  const stations = useQuery({
    queryKey:['project-stations',page],
    queryFn:({signal})=>api<{items:Station[];total:number}>('/estaciones?limite=100&pagina='+page,{signal}),
  })
  return <>
    <label>Estación<select value={value} onChange={e=>onChange(e.target.value)}>
      <option value="">Todas las autorizadas</option>
      {value && !stations.data?.items.some(s=>String(s.id_estacion)===value) &&
        <option value={value}>Estación {value}</option>}
      {stations.data?.items.map(s=><option key={s.id_estacion} value={s.id_estacion}>{s.codigo} · {s.nombre}</option>)}
    </select></label>
    {stations.error && <p role="alert">{stations.error.message}</p>}
    {(stations.data?.total ?? 0)>100 && <div className="actions">
      <button type="button" disabled={page===1} onClick={()=>setPage(page-1)}>Estaciones anteriores</button>
      <button type="button" disabled={page*100>=(stations.data?.total ?? 0)} onClick={()=>setPage(page+1)}>Más estaciones</button>
    </div>}
  </>
}

export default function ProjectIndicators({refresh}: {refresh:number}) {
  const [range,setRange] = useState({desde:'',hasta:''})
  const [station,setStation] = useState('')
  const filters = new URLSearchParams()
  if (range.desde) filters.set('desde',range.desde)
  if (range.hasta) filters.set('hasta',range.hasta)
  if (station) filters.set('estacion',station)
  const result = useQuery({
    queryKey:['project',filters.toString()], refetchInterval:refresh || false,
    queryFn:({signal})=>api<Summary>('/reportes/proyecto?'+filters,{signal}),
  })
  const data = result.data
  return <section className="card project-kpis">
    <h2>Indicadores del proyecto</h2>
    <p className="hint">Datos sintéticos académicos · Hora de Bolivia · Los saldos y la autonomía usan existencias actuales.</p>
    <div className="report-filters">
      <label>Desde<input type="date" value={range.desde} onChange={e=>setRange({...range,desde:e.target.value})}/></label>
      <label>Hasta del proyecto<input type="date" value={range.hasta} onChange={e=>setRange({...range,hasta:e.target.value})}/></label>
      <StationFilter value={station} onChange={setStation}/>
      <button className="button secondary" onClick={()=>setRange(historical)}>Enero a julio de 2025</button>
      <button className="button secondary" onClick={()=>{setRange({desde:'',hasta:''});setStation('')}}>Últimos 7 días</button>
    </div>
    {result.isPending && <p role="status">Calculando indicadores…</p>}
    {result.error && <p className="error" role="alert">{result.error.message}</p>}
    {data && <>
      <p>{display(data.desde)} al {display(data.hasta)} · {data.items.length} indicadores autorizados</p>
      {groups.map((name,index)=><section key={name}>
        <h3>Integrante {index+1} · {name}</h3>
        <div className="project-grid">
          {data.items.filter(item=>Math.floor((item.numero-1)/3)===index).map(item=>{
            const params = new URLSearchParams({tipo:item.id,desde:data.desde,hasta:data.hasta})
            if (station) params.set('estacion',station)
            return <article key={item.id}>
              <h4>{item.numero}. {item.titulo}</h4>
              {item.aviso ? <p>{item.aviso}</p> : <>
                <strong>{item.valor===null?'Sin base de cálculo':display(item.valor)+' '+item.unidad}</strong>
                {!!item.grupos?.length && <details><summary>Principales cilindradas</summary>
                  {item.grupos.map(g=><div key={g.categoria}>
                    {g.categoria}{g.categoria==='Sin dato'?'':' cc'} · {display(g.litros)} L
                    <meter aria-label={'Litros en '+g.categoria} max={item.valor || 1} value={g.litros}/>
                  </div>)}
                </details>}
                <Link to={'/app/reportes?'+params}>Ver reporte y exportar</Link>
              </>}
            </article>
          })}
        </div>
      </section>)}
    </>}
  </section>
}
