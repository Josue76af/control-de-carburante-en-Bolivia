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
  return repararEtiqueta(String(value))
}

// Solo se recuperan palabras del catálogo. Los demás caracteres perdidos son ambiguos.
const originales = [
  'Medición', 'académica', 'académico', 'Estación', 'Diésel', 'Política', 'sintética',
  'sintético', 'histórico', 'demostración', 'Demostración', 'Joaquín', 'Simón', 'Potosí',
  'Administración', 'Información', 'Código', 'Vehículo', 'Descripción', 'Operación',
  'Identificación', 'Atención', 'Subvención', 'Auditoría', 'Habilitación', 'Resolución',
]
const equivalencias = new Map(originales.map(palabra => [
  palabra.replace(/[áéíóúñü]/g, '*'), palabra,
]))

export function repararEtiqueta(texto: string) {
  if (!/[\uFFFD\u00C3]/.test(texto)) return texto
  return texto.replace(/(?:\u00C3[\u00A1\u00A9\u00AD\u00B3\u00BA\u00B1\u00BC]|[\p{L}\uFFFD])+/gu, palabra => {
    const clave = palabra.replace(/\uFFFD+|\u00C3[\u00A1\u00A9\u00AD\u00B3\u00BA\u00B1\u00BC]/g, '*')
    return equivalencias.get(clave) ?? palabra
  })
}
