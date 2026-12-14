import { expect, test } from '@playwright/test'
import { repararEtiqueta } from '../src/services/presentacion'

test('restaura las etiquetas dañadas de la semilla y conserva texto desconocido', () => {
  const etiquetas = [
    'Medición académica con diferencia de 700 L', 'Escenario sintético',
    'Bloqueo académico para demostración', 'Reclamo de ejemplo para la demostración.',
    'Escenario académico reproducible', 'Operador histórico sintético 20',
    'Política académica sintética SIGES', 'Estación académica 01', 'Estación Potosí 06',
    'Diésel', 'Joaquín', 'Simón', 'Información', 'Administración',
  ]
  for (const texto of etiquetas) {
    expect(repararEtiqueta(texto)).toBe(texto)
    expect(repararEtiqueta(texto.replace(/[éíó]/g, '\uFFFD\uFFFD'))).toBe(texto)
    expect(repararEtiqueta(Buffer.from(texto).toString('latin1'))).toBe(texto)
  }
  expect(repararEtiqueta('Otro dato \uFFFD sin fuente')).toBe('Otro dato \uFFFD sin fuente')
})
