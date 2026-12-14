export type User = { id_usuario: number; usuario: string; nombre_completo: string; roles: string[] }
export type Config = { mode: 'oracle' | 'demo'; counts?: Record<string, number>; biometria_simulada?: boolean }

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, {
      credentials: 'same-origin',
      ...options,
      headers: { ...(options?.body ? { 'Content-Type': 'application/json' } : {}), ...options?.headers },
    })
  } catch (error) {
    if (options?.signal?.aborted) throw error
    throw new ApiError(503, 'El servicio está interrumpido. Vuelve a intentarlo en unos instantes.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) {
    const message = typeof data?.detail === 'string' ? data.detail : response.status === 422
      ? 'Revisa los datos ingresados.'
      : 'No se pudo completar la solicitud.'
    throw new ApiError(response.ok ? 503 : response.status, message)
  }
  return data as T
}

export function post<T>(path: string, payload?: object) {
  return api<T>(path, { method: 'POST', body: payload ? JSON.stringify(payload) : undefined })
}

export const roles = {
  PROPIETARIO: 'Propietario',
  OPERADOR: 'Operador de estación',
  ADMIN_ESTACION: 'Administrador de estación',
  SUPERVISOR: 'Supervisor regional',
  ADMIN_CENTRAL: 'Administrador central',
  AUDITOR: 'Auditor',
}
