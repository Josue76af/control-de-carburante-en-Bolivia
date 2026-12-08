import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { ArrowLeft, ArrowRight, ShieldCheck } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { Brand } from '../../components/Brand'
import { ApiError, api, post, roles, type Config, type User } from '../../services/api'

const credentials = z.object({
  usuario: z.string().trim().min(1, 'Ingresa tu usuario o CI.').max(60),
  clave: z.string().min(1, 'Ingresa tu contraseña.').max(256),
})

export default function SignIn() {
  const { data, isError, isPending } = useQuery({ queryKey: ['config'], queryFn: () => api<Config>('/config'), retry: false })
  const client = useQueryClient()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [recovery, setRecovery] = useState(false)
  const [message, setMessage] = useState('')
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(credentials) })

  async function enter(path: string, body: object) {
    setBusy(true)
    setError('')
    try {
      await post(path, body)
      const user = await api<User>('/me')
      client.removeQueries({ predicate: query => query.queryKey[0] !== 'config' })
      client.setQueryData(['me'], user)
      const next = params.get('volver')
      navigate(next?.startsWith('/app/') && !next.includes('\\') ? next : '/app', { replace: true })
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  return <main className="sign-in">
    <div className="sign-visual"><Brand/><div><ShieldCheck size={36}/><h1>Gestión inteligente.<br/>Control transparente.</h1></div><small>DEVAST × UMSS</small></div>
    <div className="sign-body"><Link to="/" className="back-link"><ArrowLeft size={17}/> Volver al inicio</Link>
      <section className="sign-form">
        <p className="eyebrow">{data?.mode === 'demo' ? 'DATOS SINTÉTICOS' : 'ACCESO A SIGES-BO'}</p>
        <h2>{data?.mode === 'demo' ? 'Elige un perfil' : recovery ? 'Recuperar contraseña' : 'Iniciar sesión'}</h2>
        {isPending && <p role="status">Conectando con el servicio…</p>}
        {isError && <p className="error" role="alert">El servicio está interrumpido. Vuelve a intentarlo en unos instantes.</p>}
        {data?.mode === 'demo' && <><p>Explora los módulos con un perfil de demostración.</p><div className="role-list">
          {Object.entries(roles).map(([role, label]) => <button className="role-button" disabled={busy} key={role}
            onClick={() => void enter('/demo/role', { role })}>{label}<ArrowRight size={17}/></button>)}
        </div></>}
        {data?.mode === 'oracle' && (recovery ? <form onSubmit={async event => {
          event.preventDefault()
          const form = new FormData(event.currentTarget)
          setBusy(true); setError(''); setMessage('')
          try {
            await post('/auth/recuperacion', { usuario: form.get('usuario') })
            setMessage('Si la cuenta tiene un correo habilitado, recibirás un enlace de recuperación.')
          } catch (reason) { setError((reason as ApiError).message) }
          finally { setBusy(false) }
        }}>
          <label>Usuario o CI<input name="usuario" maxLength={60} autoComplete="username" required/></label>
          <button className="button primary" disabled={busy}>Enviar enlace</button>
          <button type="button" className="back-link" onClick={() => { setRecovery(false); setError(''); setMessage('') }}>Volver a iniciar sesión</button>
        </form> : <form onSubmit={handleSubmit(body => enter('/login', body))}>
          <label>Usuario o CI<input {...register('usuario')} autoComplete="username" aria-invalid={!!errors.usuario}/>{errors.usuario && <small>{errors.usuario.message}</small>}</label>
          <label>Contraseña<input {...register('clave')} type="password" autoComplete="current-password" aria-invalid={!!errors.clave}/>{errors.clave && <small>{errors.clave.message}</small>}</label>
          <button className="button primary" disabled={busy}>Ingresar <ArrowRight size={17}/></button>
          <button type="button" className="back-link" onClick={() => { setRecovery(true); setError('') }}>Olvidé mi contraseña</button>
        </form>)}
        {message && <p role="status">{message}</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </section>
    </div>
  </main>
}
