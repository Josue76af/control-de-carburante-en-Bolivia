import { useEffect, useRef, useState } from 'react'
import { circleMarker, latLngBounds, map, tileLayer, type CircleMarker } from 'leaflet'
import { MapPin } from 'lucide-react'
import 'leaflet/dist/leaflet.css'

export type Station = { nombre: string; departamento: string; latitud: number; longitud: number }

export const demoStations: Station[] = [
  { nombre: 'Valle Central', departamento: 'Cochabamba', latitud: -17.39, longitud: -66.15 },
  { nombre: 'Altiplano Norte', departamento: 'La Paz', latitud: -16.5, longitud: -68.15 },
  { nombre: 'Llanos del Este', departamento: 'Santa Cruz', latitud: -17.78, longitud: -63.18 },
  { nombre: 'Puerta del Sur', departamento: 'Tarija', latitud: -21.53, longitud: -64.73 },
  { nombre: 'Ruta del Salar', departamento: 'Potosí', latitud: -19.58, longitud: -65.75 },
  { nombre: 'Ruta del Lago', departamento: 'Oruro', latitud: -17.96, longitud: -67.11 },
  { nombre: 'Valles del Sur', departamento: 'Chuquisaca', latitud: -19.04, longitud: -65.26 },
  { nombre: 'Llanura Verde', departamento: 'Beni', latitud: -14.83, longitud: -64.9 },
  { nombre: 'Amazonía Norte', departamento: 'Pando', latitud: -11.03, longitud: -68.77 },
]

export default function StationMap() {
  const holder = useRef<HTMLDivElement>(null)
  const markers = useRef<CircleMarker[]>([])
  const [selected, setSelected] = useState<number | null>(null)

  useEffect(() => {
    if (!holder.current) return
    const instance = map(holder.current, { scrollWheelZoom: false })
    tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(instance)
    const bounds = latLngBounds(demoStations.map(item => [item.latitud, item.longitud]))
    instance.fitBounds(bounds, { padding: [20, 20] })
    markers.current = demoStations.map((station, index) => {
      const marker = circleMarker([station.latitud, station.longitud], {
        radius: 8, weight: 2, color: '#0f2335', fillColor: '#37d3ae', fillOpacity: 1,
      }).addTo(instance)
      marker.bindPopup(station.nombre + ' · ' + station.departamento)
      marker.on('click', () => setSelected(index))
      return marker
    })
    return () => { instance.remove(); markers.current = [] }
  }, [])

  return <div className="map-card">
    <div ref={holder} className="station-map" aria-label="Mapa de estaciones ficticias"/>
    <div className="station-list">
      {demoStations.map((station, index) => <button key={station.departamento} type="button"
        aria-pressed={selected === index} onClick={() => {
          setSelected(index)
          markers.current[index]?.openPopup()
        }}>
        <MapPin size={17}/><span><strong>{station.departamento}</strong><small>{station.nombre}</small></span>
      </button>)}
    </div>
  </div>
}
