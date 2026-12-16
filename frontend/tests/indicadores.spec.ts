import { expect, test } from '@playwright/test'

test('indicadores en móvil, período histórico y detalle por estación',async ({page})=>{
  await page.setViewportSize({width:360,height:800})
  const kinds = ['cupos','concentracion','cilindradas','balance','autonomia','incrementos','capacidad24','trayectos','alertas']
  const catalog = kinds.map(id=>({id,titulo:id,proyecto:true,por_estacion:id!=='cupos'}))
  let report: URL | undefined
  await page.route('**/api/v1/**',async route=>{
    const url = new URL(route.request().url())
    const path = url.pathname.slice('/api/v1'.length)
    let json:unknown = {items:[],total:0}
    if(path==='/config') json={mode:'oracle'}
    if(path==='/me') json={roles:['ADMIN_CENTRAL'],id_usuario:1,nombre_completo:'QA',usuario:'qa'}
    if(path==='/resumen') json={indicadores:[],serie:[]}
    if(path==='/estaciones') json={items:[{id_estacion:7,nombre:'Prueba',codigo:'E7'}],total:1}
    if(path==='/reportes') json=catalog
    if(path==='/reportes/proyecto') {
      json={desde:url.searchParams.get('desde') || '2025-01-06',hasta:url.searchParams.get('hasta') || '2025-01-12',
        items:kinds.map((id,index)=>({id,numero:index+1,titulo:id,valor:2,unidad:'L',
          aviso:!index && url.searchParams.has('estacion')?'Sin desglose por estación':undefined}))}
    }
    if(path==='/reportes/balance') {
      report=url
      json={titulo:'Balance por tanque',columnas:['tanque'],items:[{tanque:'T1'}],total:21,
        desde:'2025-01-01',hasta:'2025-07-31'}
    }
    await route.fulfill({json})
  })
  await page.goto('/app')
  const section = page.locator('.project-kpis')
  await expect(section.getByRole('article')).toHaveCount(9)
  await expect(section.getByRole('heading',{level:3})).toHaveCount(3)
  await section.getByText('Enero a julio de 2025').click()
  await expect(section.getByText(/01\/01\/2025 al 31\/07\/2025/)).toBeVisible()
  await section.getByRole('combobox',{name:'Estación'}).selectOption('7')
  await expect(section.getByText('Sin desglose por estación')).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  await section.getByRole('article').filter({hasText:'4. balance'}).getByRole('link').click()
  await expect(page.getByText('Balance por tanque')).toBeVisible()
  expect(Object.fromEntries(report!.searchParams)).toMatchObject({desde:'2025-01-01',hasta:'2025-07-31',estacion:'7'})
  await page.getByRole('button',{name:'Siguiente'}).click()
  await expect.poll(()=>report?.searchParams.get('pagina')).toBe('2')
  for (const name of ['PDF','CSV','XLSX']) await expect(page.getByRole('button',{name})).toBeVisible()
})
