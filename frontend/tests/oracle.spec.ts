import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

test.use({trace:'off',video:'off'})
const url=process.env.SIGES_ORACLE_WEB_URL
const file=process.env.SIGES_QA_CUENTAS
const titles:Record<string,string>={PROPIETARIO:'Mi consumo',OPERADOR:'Mi turno',ADMIN_ESTACION:'Control de estación',
  SUPERVISOR:'Supervisión regional',ADMIN_CENTRAL:'Gestión nacional',AUDITOR:'Fiscalización'}

for(const [role,title] of Object.entries(titles)){
  test('Oracle · '+role,async({page})=>{
    test.skip(!url || !file,'Requiere el servidor y las cuentas Oracle locales.')
    if(!['127.0.0.1','localhost'].includes(new URL(url!).hostname)) throw Error('Se requiere servidor local')
    const account=readFileSync(file!,'utf8').trim().split(/\r?\n/).slice(1).map(row=>row.split(',')).find(row=>row[1]===role)
    if(!account) throw Error('Falta la cuenta local solicitada')
    const login=await page.request.post(url+'/api/v1/login',{data:{usuario:account[0],clave:account[2]}})
    expect(login.status()).toBe(200)
    await page.goto(url+'/app')
    await expect(page.getByRole('heading',{name:title})).toBeVisible()
    await page.getByLabel('Hasta',{exact:true}).fill('2025-02-04')
    await expect(page.getByRole('heading',{name:'Litros despachados por día'})).toBeVisible()
    await page.getByRole('button',{name:'Ver operaciones'}).first().click()
    await expect(page.getByRole('heading',{name:'Operaciones del período'})).toBeVisible()
    await expect(page.getByRole('alert')).toHaveCount(0)
  })
}
