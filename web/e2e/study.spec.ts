import { test, expect } from '@playwright/test'

test('latest window wins while a previous response is pending', async ({page}) => {
  let release!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  const responses: string[] = []
  await page.route('**/api/results*', async route => {
    const params = new URL(route.request().url()).searchParams
    const years = Number(params.get('years'))
    if (years === 9) await gate
    responses.push(String(years))
    await route.fulfill({ json: {result: String(years), total:1, cells:1, ranked:1,
      rows:[{id:'3167777', name:'Sanremo', country:'IT', cell:'ecmwf_ifs:o1280:656:57',
        rank:1,value:years,days:years*31,occurrences:years,zero_daylight:0}]} })
  })
  await page.goto('/')
  await page.getByRole('button',{name:'2021–2025'}).click({timeout:3000})
  await expect(page.getByRole('row',{name:/Sanremo/})).toContainText('5.00')
  release()
  await expect.poll(() => responses).toEqual(['5','9'])
  await expect(page.getByRole('row',{name:/Sanremo/})).toContainText('5.00')
})

if (process.env.SUNWARD_STUDY) {
  test('browse both actual windows and use the keyboard to find a reference', async ({page}) => {
    test.setTimeout(90000)
    const errors:string[] = []
    page.on('pageerror', e => errors.push(e.message))
    page.on('console', e => { if (e.type()==='error') errors.push(e.text()) })
    await page.goto('/')
    await expect(page.getByText('77,099 towns')).toBeVisible({timeout:60000})
    await expect(page.getByText(/30,284 of 30,401/)).toBeVisible()
    await page.screenshot({path:'test-results/desktop.png'})
    await page.getByRole('button',{name:'Next page'}).click()
    await expect(page.getByText('31–60')).toBeVisible()
    await page.getByLabel('Sort results').selectOption('name')
    await expect(page.getByText('1–30')).toBeVisible()
    const field = page.getByLabel('Find a town')
    await field.focus()
    await page.keyboard.type('Sanremo')
    const row = page.getByRole('row',{name:/Sanremo/})
    await expect(row).toContainText('1.22')
    await expect(page.getByText("1 town", {exact:true})).toBeVisible({timeout:1500})
    await page.getByRole('button',{name:'2021–2025'}).click()
    await expect(row).toContainText('1.20')
    await page.setViewportSize({width:390,height:844})
    await page.screenshot({path:'test-results/phone.png'})
    expect(await page.locator('body').evaluate(el => el.scrollWidth)).toBeLessThanOrEqual(390)
    expect(errors).toEqual([])
  })
}
