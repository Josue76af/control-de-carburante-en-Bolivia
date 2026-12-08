import { expect, test } from '@playwright/test'

test('PWA muestra aviso offline sin conservar consultas privadas', async ({ page, context }) => {
  const productionURL = process.env.SIGES_PWA_URL
  test.skip(!productionURL, 'Requiere una compilación de producción en SIGES_PWA_URL')
  await page.goto(productionURL!)
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready
  })
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true)
  const cachePaths = await page.evaluate(async () => {
    const cache = await caches.open('siges-public-v1')
    return (await cache.keys()).map(request => new URL(request.url).pathname).sort()
  })
  expect(cachePaths).toEqual(['/offline.html', '/siges-icon.svg'])
  await context.setOffline(true)
  await page.goto(new URL('/app/inventario', productionURL).toString())
  await expect(page.getByRole('heading', { name: 'Sin conexión' })).toBeVisible()
  await context.setOffline(false)
  await page.getByRole('link', { name: 'Volver a intentar' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('gestión inteligente')
})
