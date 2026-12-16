import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Brand } from '../../components/Brand'
import { post } from '../../services/api'

export default function ResetPassword() {
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token'))
  useEffect(() => {
    if (token) history.replaceState(history.state, '', location.pathname)
  }, [token])
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  return <main className="reset-body"><Brand/><section className="card sign-form">
    <h1>Restablecer contraseña</h1>
    {!token ? <p className="error">El enlace de recuperación es inválido.</p> : done
      ? <p role="status">Contraseña actualizada. Puedes iniciar sesión.</p> : <form onSubmit={async event => {
        event.preventDefault()
        const form = new FormData(event.currentTarget)
        if (form.get('clave') !== form.get('confirmacion')) {
          setError('Las contraseñas deben coincidir.')
          return
        }
        setBusy(true); setError('')
        try {
          await post('/auth/restablecer', { token, clave: form.get('clave') })
          setDone(true)
        } catch (reason) { setError((reason as Error).message) }
        finally { setBusy(false) }
      }}>
        <label>Nueva contraseña<input type="password" name="clave" autoComplete="new-password" minLength={12} maxLength={256} required/></label>
        <label>Repetir contraseña<input type="password" name="confirmacion" autoComplete="new-password" minLength={12} maxLength={256} required/></label>
        <button className="button primary" disabled={busy}>Guardar contraseña</button>
      </form>}
    {error && <p className="error" role="alert">{error}</p>}
    <Link to="/ingresar" className="back-link">Iniciar sesión</Link>
  </section></main>
}
