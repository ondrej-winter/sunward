import { test,expect } from '@playwright/test'

const tiles='https://tile.openstreetmap.org/'
if(process.env.SUNWARD_LIVE_MAP){
  test('live interactive basemap uses the normal browser cache and visible credit',async ({page,baseURL})=>{
    const log:string[]=[]
    page.on('console',message=>{if(message.type()==='error')log.push(message.text());if(message.text().startsWith('Map issue'))console.log(message.text())})
    page.on('pageerror',e=>log.push(e.message))
    await page.goto('/')
    const tile=page.waitForResponse(r=>r.url().startsWith(tiles),{timeout:12000})
    await page.getByRole('button',{name:'Show map'}).click({timeout:3000})
    const response=await tile.catch(()=>{throw Error(log.join(', ')||'No raster response')})
    const headers=await response.request().allHeaders()
    console.log(response.status(),response.url(),headers['referer'],headers['user-agent'],response.headers()['cache-control'])
    expect(response.ok()).toBe(true)
    expect(response.url()).toMatch(/^https:\/\/tile\.openstreetmap\.org\/\d+\/\d+\/\d+\.png$/)
    expect(headers['referer']).toBe(baseURL+'/')
    expect(headers['user-agent']).toContain('Mozilla')
    expect(headers['cache-control']).toBeUndefined()
    expect(headers.pragma).toBeUndefined()
    await expect(page.getByText('Map ready',{exact:true})).toBeVisible({timeout:15000})
    for(const width of [1280,390]){
      await page.setViewportSize({width,height:900})
      const credit=page.getByRole('link',{name:'© OpenStreetMap contributors'})
      await expect(credit).toBeVisible()
      await expect(credit).toHaveAttribute('href','https://www.openstreetmap.org/copyright')
      await page.getByRole('region',{name:'Geographic map',exact:true}).screenshot({path:'test-results/live-'+width+'.png'})
    }
  })
}
if(process.env.SUNWARD_STUDY){
  test('retain cached comparison during an independent map outage and retry',async ({page})=>{
    test.setTimeout(90000)
    let blocked=true
    await page.route(tiles+'**',route=>blocked?route.abort():route.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAQAAAAEACAIAAADTED8xAAACv0lEQVR4nO3TMQ0AMAzAsPKnOk2jMBg9YskA8mTOu5A16wWwyACkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSPsAWSmqxRfC3wAAAABJRU5ErkJggg==','base64')}))
    await page.goto('/')
    await page.getByRole('button',{name:'Show map'}).click({timeout:3000})
    await expect(page.getByText(/Geographic map unavailable/)).toBeVisible()
    await page.getByLabel('Find a town').fill('Seborga')
    await page.getByText('Compare with Sanremo',{exact:true}).click({timeout:50000})
    await expect(page.getByText(/Difference 0.00 days/)).toBeVisible()
    blocked=false
    await page.getByRole('button',{name:'Retry map'}).click()
    await expect(page.getByText('Map ready',{exact:true})).toBeVisible()
  })
}
