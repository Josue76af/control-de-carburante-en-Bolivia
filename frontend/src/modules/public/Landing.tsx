import { lazy, Suspense, useState } from 'react'
import { Activity, ArrowDown, ArrowRight, BarChart3, CarFront, ChevronDown, Database, Fingerprint, Fuel, Gauge, MapPin, Menu, Play, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { Brand } from '../../components/Brand'
import { api, type Config } from '../../services/api'

const StationMap = lazy(() => import('./StationMap'))
const navigation = [
  ['Inicio', '#inicio'], ['Plataforma', '#plataforma'], ['Funcionalidades', '#funcionalidades'],
  ['Estaciones', '#estaciones'], ['Estadísticas', '#estadisticas'], ['Nosotros', '#nosotros'],
]
const features = [
  { icon: CarFront, title: 'Vehículos y cupos', body: 'Consulta tus vehículos y el saldo semanal compartido por los que tienen subvención.' },
  { icon: Fuel, title: 'Punto de abastecimiento', body: 'Verifica el vehículo, revisa el cálculo por tarifa y registra el despacho.' },
  { icon: Gauge, title: 'Inventario de estaciones', body: 'Consulta la capacidad y el saldo estimado de los tanques por combustible.' },
  { icon: ShieldCheck, title: 'Control y trazabilidad', body: 'Revisa alertas y cambios registrados según los permisos de tu perfil.' },
]
const walkthrough = [
  { icon: Fingerprint, label: 'Identificación', body: 'El operador localiza el vehículo y comprueba los datos del comprador antes de evaluar una carga.' },
  { icon: Gauge, label: 'Validación', body: 'La estación revisa la compatibilidad del combustible, el inventario y el saldo subvencionado.' },
  { icon: Database, label: 'Registro', body: 'El historial relaciona cada abastecimiento con su estación, vehículo, litros y monto.' },
]
const faqs = [
  ['¿Cómo se calcula el cupo?', 'El cupo inicial académico es de 30 litros por persona cada semana. Los vehículos habilitados del mismo propietario lo comparten. La renovación ocurre el lunes a las 00:00, hora de Bolivia.'],
  ['¿Qué pasa si se agota el cupo?', 'Si se cumplen las demás validaciones, se aplica la tarifa internacional a los litros que superen el saldo subvencionado.'],
  ['¿Las estaciones del mapa son reales?', 'Las ubicaciones son ejemplos académicos ficticios. Solo ilustran la distribución departamental.'],
  ['¿Quién desarrolla SIGES-BO?', 'DEVAST desarrolla SIGES-BO como proyecto académico de la Universidad Mayor de San Simón. Es independiente de las instituciones gubernamentales.'],
]

export default function Landing() {
  const [menu, setMenu] = useState(false)
  const [step, setStep] = useState(0)
  const { data } = useQuery({ queryKey: ['config'], queryFn: () => api<Config>('/config'), retry: false })
  const counts = data?.mode === 'demo' ? data.counts : undefined
  const active = walkthrough[step]

  return <div className="public-site" id="inicio">
    <a className="skip-link" href="#contenido">Saltar al contenido</a>
    <header className="public-header">
      <div className="public-container nav-inner">
        <Brand/>
        <button type="button" className="public-menu icon-button" aria-label="Menú de navegación"
          aria-expanded={menu} onClick={() => setMenu(!menu)}><Menu size={21}/></button>
        <nav aria-label="Navegación principal" className={menu ? 'public-nav open' : 'public-nav'}>
          {navigation.map(([label, href]) => <a key={href} href={href} onClick={() => setMenu(false)}>{label}</a>)}
        </nav>
        <Link className="button nav-login" to="/ingresar">Iniciar sesión <ArrowRight size={15}/></Link>
      </div>
    </header>
    <main id="contenido">
      <section className="hero">
        <img className="hero-photo" src="/estacion-bolivia.webp" alt="" fetchPriority="high"/>
        <div className="hero-shade"/>
        <div className="public-container hero-inner">
          <div className="hero-copy">
            <p className="eyebrow hero-tag"><span/> PLATAFORMA ACADÉMICA BOLIVIANA</p>
            <h1>Tecnología y transparencia para una <em>gestión inteligente</em> del combustible en Bolivia</h1>
            <p className="hero-description">Estaciones de servicio, cupos de subvención y control de abastecimiento en una misma plataforma.</p>
            <div className="hero-actions">
              <Link className="button primary" to="/ingresar">Iniciar sesión <ArrowRight size={18}/></Link>
              <a className="button hero-outline" href="#plataforma">Explorar plataforma <ArrowDown size={16}/></a>
            </div>
            {data?.mode === 'demo' ? <Link className="demo-link" to="/ingresar"><Play size={17}/> Ver demostración</Link>
              : <a className="demo-link" href="#recorrido"><Play size={17}/> Ver demostración</a>}
          </div>
          <aside className="hero-preview" aria-label="Vista ilustrativa del panel operativo">
            <div className="preview-heading"><span className="preview-icon"><Activity size={18}/></span>
              <div><strong>Panel operativo</strong><small>Vista ilustrativa</small></div>
              <span className="preview-indicator" aria-hidden="true"/>
            </div>
            <dl className="preview-readings">
              <div><dt>Cupo semanal inicial</dt><dd>30 <small>L</small></dd></div>
              <div><dt>Cobertura prevista</dt><dd>9 <small>dptos.</small></dd></div>
            </dl>
            <div className="preview-footer"><ShieldCheck size={15}/> Gestión inteligente. Control transparente.</div>
          </aside>
        </div>
      </section>
      <section className="public-container stat-band" id="estadisticas" aria-label="Indicadores de alcance">
        {(counts ? [
          [counts.estaciones, 'Estaciones sintéticas', Fuel],
          [counts.vehiculos, 'Vehículos sintéticos', CarFront],
          [counts.propietarios, 'Propietarios sintéticos', ShieldCheck],
          [counts.operaciones, 'Operaciones sintéticas', BarChart3],
        ] as const : [
          [9, 'Departamentos en el mapa de ejemplo', MapPin],
          [6, 'Perfiles de acceso definidos', ShieldCheck],
          [30, 'Litros de cupo semanal inicial', Gauge],
        ] as const).map(([value, label, Icon]) => <div className="stat" key={label}>
          <span className="feature-icon"><Icon size={21}/></span>
          <div><strong>{value?.toLocaleString('es-BO')}</strong><small>{label}</small></div>
        </div>)}
      </section>
      <section className="section public-container" id="plataforma">
        <div className="section-intro"><p className="eyebrow">LA PLATAFORMA</p>
          <h2>Una operación conectada, del cupo al despacho.</h2>
          <p>Los propietarios consultan su saldo e historial. Las estaciones pueden revisar vehículos, tarifas, inventario y alertas según su perfil.</p>
        </div>
        <div className="feature-grid" id="funcionalidades">
          {features.map(({ icon: Icon, title, body }) => <article className="feature card" key={title}>
            <span className="feature-icon"><Icon size={22}/></span><h3>{title}</h3><p>{body}</p>
          </article>)}
        </div>
      </section>
      <section className="section section-tint" id="estaciones"><div className="public-container">
        <div className="section-intro"><p className="eyebrow">COBERTURA DE DEMOSTRACIÓN</p>
          <h2>Estaciones en el mapa de Bolivia</h2><p>Selecciona un departamento para ver su estación ficticia.</p>
        </div>
        <Suspense fallback={<div className="skeleton map-placeholder" role="status">Cargando mapa…</div>}><StationMap/></Suspense>
      </div></section>
      <section className="section public-container walkthrough" id="recorrido">
        <div className="section-intro"><p className="eyebrow">RECORRIDO DE ABASTECIMIENTO</p>
          <h2>Así se registra una carga</h2>
          <div className="walkthrough-steps">{walkthrough.map(({ label }, index) =>
            <button type="button" aria-pressed={step === index} key={label} onClick={() => setStep(index)}>{label}</button>)}</div>
        </div>
        <article className="card walkthrough-detail" aria-live="polite"><span className="feature-icon"><active.icon size={26}/></span><h3>{active.label}</h3><p>{active.body}</p></article>
      </section>
      <section className="section section-tint"><div className="public-container faq-layout">
        <div className="section-intro"><p className="eyebrow">AYUDA</p><h2>Preguntas frecuentes</h2></div>
        <div>{faqs.map(([question, answer]) => <details className="faq" key={question}><summary>{question}<ChevronDown size={18}/></summary><p>{answer}</p></details>)}</div>
      </div></section>
    </main>
    <footer className="public-footer" id="nosotros"><div className="public-container footer-inner">
      <Brand/><div><strong>DEVAST × UMSS</strong><p>Universidad Mayor de San Simón · Cochabamba, Bolivia</p>
        <p>Proyecto académico independiente de las instituciones gubernamentales.</p></div>
      <a href="https://github.com/Josue76af/control-de-carburante-en-Bolivia/issues">Contacto del proyecto <ArrowRight size={16}/></a>
    </div></footer>
  </div>
}
