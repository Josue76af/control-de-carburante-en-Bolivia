import { useState } from 'react'
import Records from './Records'

function localDay() {
  return new Intl.DateTimeFormat('en-CA', {timeZone:'America/La_Paz',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())
}
export default function ActivityHistory({plate=''}:{plate?:string}) {
  const today=localDay()
  const initial=new Date(today+'T12:00:00Z')
  initial.setUTCDate(initial.getUTCDate()-29)
  const [period,setPeriod]=useState({desde:initial.toISOString().slice(0,10),hasta:today})
  const [error,setError]=useState('')
  const path='/actividad?'+new URLSearchParams({...period,placa:plate})
  return <section><h2>Historial de abastecimiento</h2>
    <form className="report-filters" onSubmit={event=>{
      event.preventDefault()
      const form=new FormData(event.currentTarget)
      const desde=String(form.get('desde')),hasta=String(form.get('hasta'))
      if(desde>hasta || Date.parse(hasta)-Date.parse(desde)>366*86400000){setError('Elige un intervalo de hasta 367 días.');return}
      setError('');setPeriod({desde,hasta})
    }}>
      <label>Desde<input required name="desde" type="date" defaultValue={period.desde} max={today}/></label>
      <label>Hasta<input required name="hasta" type="date" defaultValue={period.hasta} max={today}/></label>
      <button className="button secondary">Consultar historial</button>
    </form>{error && <p role="alert">{error}</p>}
    <Records key={path} path={path} paginated receipts/></section>
}
