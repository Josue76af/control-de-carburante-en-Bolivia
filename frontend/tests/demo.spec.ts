import { expect, test } from '@playwright/test'

test('portada móvil, menú y recorrido público', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('gestión inteligente')
  await page.getByRole('button', { name: 'Menú de navegación' }).click()
  await page.getByRole('navigation', { name: 'Navegación principal' }).getByRole('link', { name: 'Estaciones' }).click()
  await page.getByRole('button', { name: 'Pando Amazonía Norte' }).click()
  await expect(page.getByText('Amazonía Norte · Pando')).toBeVisible()
  await page.getByRole('button', { name: 'Validación', exact: true }).click()
  await expect(page.getByText('La estación revisa la compatibilidad')).toBeVisible()
  const widths = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth])
  expect(widths[0]).toBe(widths[1])
})

test('un enlace interno requiere sesión y conserva el destino', async ({ page }) => {
  await page.goto('/app/comprobantes/SIG-123')
  await expect(page).toHaveURL(/ingresar\?volver=%2Fapp%2Fcomprobantes%2FSIG-123$/)
  await expect(page.getByRole('heading', { name: 'Elige un perfil' })).toBeVisible()
})

test('operador recorre búsqueda, simulación, confirmación y cierre', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Ver demostración' }).click()
  await page.getByRole('button', { name: 'Operador de estación' }).click()
  await expect(page.getByRole('heading', { name: 'Resumen' })).toBeVisible()
  await page.getByRole('link', { name: 'Punto de abastecimiento' }).click()
  await page.getByRole('button', { name: /SIM-0001/ }).click()
  await page.getByRole('button', { name: 'Buscar', exact: true }).click()
  await expect(page.getByText('Capacidad nominal')).toBeVisible()
  await page.getByLabel('Estación y manguera').selectOption('1')
  await page.getByLabel('Litros solicitados').fill('2.50')
  await page.getByLabel('Biometría simulada aprobada').check()
  await page.getByRole('button', { name: 'Simular carga' }).click()
  await expect(page.getByRole('heading', { name: 'Simulación aprobada' })).toBeVisible()
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: 'Confirmar carga' }).click()
  await expect(page.getByRole('heading', { name: 'Carga confirmada' })).toBeVisible()
  await page.getByLabel('Menú de perfil').click()
  await page.getByRole('button', { name: 'Cerrar sesión' }).click()
  await expect(page.getByRole('heading', { name: 'Elige un perfil' })).toBeVisible()
})

for (const profile of ['Propietario', 'Administrador de estación', 'Supervisor regional', 'Administrador central', 'Auditor']) {
  test(`panel de ${profile}`, async ({ page }) => {
    await page.goto('/ingresar')
    await page.getByRole('button', { name: profile, exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Litros despachados por día' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Punto de abastecimiento' })).toHaveCount(0)
  })
}
