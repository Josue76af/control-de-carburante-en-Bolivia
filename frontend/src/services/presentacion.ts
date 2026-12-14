const number = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 2 })

export function display(value: unknown) {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'boolean') return value ? 'Sí' : 'No'
  if (typeof value === 'number') return number.format(value)
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)) return value.split('-').reverse().join('/')
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(value)) {
    const time = new Date(/(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : value+'Z')
    if (!Number.isNaN(time.getTime())) return time.toLocaleString('es-BO',{timeZone:'America/La_Paz',hourCycle:'h23',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'})
  }
  // Etiquetas conocidas de la semilla anterior mientras se actualiza Oracle.
  const text = String(value)
  if (/^Di(?:\uFFFD+|Ã©)sel$/.test(text)) return 'Diésel'
  return text.replace(
    /^Estaci(?:\uFFFD+|Ã³|ó)n acad(?:\uFFFD+|Ã©|é)mica (0[1-9]|1[0-9]|20)$/,
    'Estación académica $1',
  )
}
