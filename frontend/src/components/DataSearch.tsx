import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api } from '../services/api'

type Item = {categoria: string; titulo: string; clave: string}
const routes: Record<string,string> = {Estaciones:'estaciones',Alertas:'alertas',Reclamos:'reclamos'}
export default function DataSearch({value,close}: {value:string;close:()=>void}) {
  const [term,setTerm]=useState('')
  const [page,setPage]=useState(1)
  useEffect(()=>{
    const timer=setTimeout(()=>{setTerm(value.trim());setPage(1)},280)
    return ()=>clearTimeout(timer)
  },[value])
  const query=useQuery({queryKey:['search',term,page],enabled:term.length>=2 && term===value.trim(),
    queryFn:({signal})=>api<{items:Item[];siguiente:boolean}>('/buscar?'+new URLSearchParams({q:term,pagina:String(page)}),{signal})})
  if(value.trim().length<2) return null
  if(term!==value.trim() || query.isPending) return <li role="status">Buscando registros…</li>
  if(query.error) return <li role="alert">{query.error.message}</li>
  return <>{query.data.items.map((r,i)=>{
    const key=encodeURIComponent(r.clave)
    const url=r.categoria==='Propietarios' ? '/app/propietarios/'+key : r.categoria==='Vehículos' ? '/app/ficha/'+key : r.categoria==='Operaciones' ? '/app/comprobantes/'+key : '/app/'+routes[r.categoria]+'?buscar='+key
    return <li key={r.categoria+r.clave}>{query.data.items[i-1]?.categoria!==r.categoria && <strong>{r.categoria}</strong>}
      <Link to={url} onClick={close}>{r.titulo}</Link></li>
  })}{!query.data.items.length && <li>Sin registros coincidentes.</li>}
    {(page>1 || query.data.siguiente) && <li><button disabled={page===1} onClick={()=>setPage(page-1)}>Anterior</button> {page} <button disabled={!query.data.siguiente} onClick={()=>setPage(page+1)}>Siguiente</button></li>}</>
}
