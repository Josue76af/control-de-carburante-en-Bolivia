import { Fuel } from 'lucide-react'
import { Link } from 'react-router'

export function Brand() {
  return <Link to="/" className="brand" aria-label="SIGES-BO, inicio">
    <span className="brand-mark"><Fuel size={21} strokeWidth={2.4}/></span>
    <span>SIGES<span className="brand-accent">-BO</span><small>GESTIÓN DE CARBURANTES</small></span>
  </Link>
}
