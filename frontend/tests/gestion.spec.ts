import { expect, test } from '@playwright/test'

test('administración central en móvil con API de prueba', async ({page}) => {
  await page.setViewportSize({width:390,height:844})
  const entries: Record<string,unknown>[] = []
  await page.route('**/api/v1/**', async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname.split('/').pop()
    if (path === 'config') return route.fulfill({json:{mode:'oracle'}})
    if (path === 'me') return route.fulfill({json:{
      id_usuario:1, usuario:'qa',nombre_completo:'Prueba local',roles:['ADMIN_CENTRAL'],
    }})
    if (path === 'propietarios' && request.method()==='POST') {
      entries.push({...request.postDataJSON(),id_persona:42,estado:'ACTIVO',fecha_registro:'2026-01-01'})
      return route.fulfill({status:201,json:{id:42}})
    }
    const items = path==='propietarios' ? entries : []
    return route.fulfill({json:{items,total:items.length}})
  })
  await page.goto('/app/gestion')
  await page.getByRole('button',{name:'Nuevo propietario'}).click()
  await page.getByLabel('CI',{exact:true}).fill('00001234')
  await page.getByLabel('Nombres',{exact:true}).fill('José')
  await page.getByLabel('Apellidos',{exact:true}).fill('Prueba')
  await page.getByRole('button',{name:'Guardar'}).click()
  await expect(page.getByText('José Prueba')).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByRole('button',{name:'Usuarios del sistema'}).click()
  await page.getByRole('button',{name:'Nueva cuenta'}).click()
  await expect(page.getByLabel('CI del propietario para ingresar')).toBeVisible()
  await page.getByRole('combobox',{name:'Rol',exact:true}).selectOption('OPERADOR')
  await expect(page.getByLabel('Estación asignada')).toBeVisible()
  await expect(page.getByLabel('CI del propietario para ingresar')).toHaveCount(0)
})
