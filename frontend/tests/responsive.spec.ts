import { expect, test } from '@playwright/test'

for (const width of [360,390,768,1024,1440,1920]) {
  test(`resumen a ${width}px`, async ({page},info)=>{
    await page.setViewportSize({width,height:900})
    await page.goto('/ingresar')
    await page.getByRole('button',{name:'Propietario',exact:true}).click()
    await expect(page.getByRole('heading',{name:'Mi consumo'})).toBeVisible()
    for(const theme of ['claro','oscuro']){
      if(theme==='oscuro') await page.getByRole('button',{name:'Activar tema oscuro'}).click()
      expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      await page.screenshot({path:info.outputPath(`propietario-${width}-${theme}.png`)})
    }
  })
}
