import {test,expect} from '@playwright/test'

if(process.env.SUNWARD_STUDY){
  test('decline January coverage while keeping the cached town usable',async ({page})=>{
    test.setTimeout(110000)
    await page.goto('/')
    await page.getByText('Stay and dates',{exact:true}).click()
    await page.getByRole('button',{name:'January',exact:true}).click()
    await page.getByRole('button',{name:'Apply dates'}).click()
    await page.getByRole('button',{name:'Check search coverage'}).click({timeout:65000})
    await expect(page.getByText(/8,481,879 missing cell-days/)).toBeVisible({timeout:35000})
    await page.getByRole('button',{name:'Decline download'}).click()
    await page.getByLabel('Sort month').selectOption('1')
    await page.getByLabel('Find a town').fill('Sanremo')
    await expect(page.getByRole('row',{name:/Sanremo/})).toContainText('1.22')
  })
}
