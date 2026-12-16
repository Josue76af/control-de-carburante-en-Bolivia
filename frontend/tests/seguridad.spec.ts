import { test, expect } from '@playwright/test'

test.use({ trace: 'off', video: 'off' })

test('recuperación limpia el fragmento y conserva el formulario', async ({page}) => {
  await page.goto('/restablecer#token=' + 'x'.repeat(48))
  await expect(page.locator('input[name="clave"]')).toBeVisible()
  await expect.poll(() => page.evaluate(() => location.hash.length)).toBe(0)
})
