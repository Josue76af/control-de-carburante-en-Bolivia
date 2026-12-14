import { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import '@fontsource-variable/manrope'
import './style.css'
import Landing from './modules/public/Landing'

const SignIn = lazy(() => import('./modules/auth/SignIn'))
const ResetPassword = lazy(() => import('./modules/auth/ResetPassword'))
const Workspace = lazy(() => import('./layouts/Workspace'))
const query = new QueryClient({ defaultOptions: { queries: { staleTime: 20_000, retry: false } } })

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => { void navigator.serviceWorker.register('/sw.js').catch(console.error) })
}

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={query}><BrowserRouter><Suspense fallback={<p className="skeleton" role="status">Cargando SIGES-BO…</p>}>
    <Routes>
      <Route path="/" element={<Landing/>}/>
      <Route path="/ingresar" element={<SignIn/>}/>
      <Route path="/restablecer" element={<ResetPassword/>}/>
      <Route path="/app/*" element={<Workspace/>}/>
      <Route path="*" element={<Navigate to="/" replace/>}/>
    </Routes>
  </Suspense></BrowserRouter></QueryClientProvider>,
)
