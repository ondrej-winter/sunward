import { tileImage } from './tiles'
import { test, expect } from '@playwright/test'

if (process.env.SUNWARD_STUDY) {
  test('decline January coverage while keeping the cached town usable', async ({ page }) => {
    test.setTimeout(110000)
    await page.goto('/')
    await page.getByText('Stay and dates', { exact: true }).click()
    await page.getByRole('button', { name: 'January', exact: true }).click()
    await page.getByRole('button', { name: 'Apply dates' }).click()
    await page.getByRole('button', { name: 'Check search coverage' }).click({ timeout: 65000 })
    await expect(page.getByText(/8,481,879 missing cell-days/)).toBeVisible({ timeout: 35000 })
    await page.getByRole('button', { name: 'Decline download' }).click()
    await page.getByLabel('Sort month').selectOption('1')
    await page.getByLabel('Find a town').fill('Sanremo')
    await expect(page.getByRole('row', { name: /Sanremo/ })).toContainText('1.22')
  })
}

test('weather retry recovers without closing the geographic map', async ({ page }) => {
  test.setTimeout(80000)
  let state = 'idle'
  const path = '**/api/downloads/'
  const progress = () => ({
    id: state === 'idle' ? '' : 'job',
    state,
    total: 31,
    written: state === 'complete' ? 31 : 0,
    remaining: state === 'complete' ? 0 : 31,
    queued: 0,
    active: 0,
    failed: state === 'failed' ? 31 : 0,
    message: state === 'failed' ? 'Tuks unreachable' : '',
  })
  await page.route(path + 'status', (route) => route.fulfill({ json: progress() }))
  await page.route(path + 'preview', (route) =>
    route.fulfill({
      json: {
        token: 'controlled',
        periods: [],
        cells: 1,
        requests: 1,
        missing: 31,
        cached: 0,
        seconds: null,
        bytes: null,
      },
    }),
  )
  await page.route(path + 'start/*', (route) => {
    state = 'failed'
    return route.fulfill({ json: progress() })
  })
  await page.route(path + 'resume', (route) => {
    state = 'complete'
    return route.fulfill({ json: progress() })
  })
  await page.route('https://tile.openstreetmap.org/**', (route) =>
    route.fulfill({ contentType: 'image/png', body: tileImage }),
  )
  await page.goto('/')
  await page.getByRole('button', { name: 'Show map' }).click()
  await expect(page.getByText('Map ready', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Check search coverage' }).click({ timeout: 50000 })
  await expect(page.getByText(/Estimated transfer unknown/)).toBeVisible()
  await page.getByRole('button', { name: 'Start download' }).click()
  await expect(page.getByText(/Tuks unreachable/)).toBeVisible()
  await expect(page.getByText('Map ready', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Retry weather' }).click()
  await expect(page.getByText('Weather download · complete')).toBeVisible()
})

if (process.env.SUNWARD_STUDY) {
  test('only deliberate selection can request a town month', async ({ page }) => {
    test.setTimeout(80000)
    const opens: string[] = []
    await page.route('**/api/downloads/open', (route) => {
      const { town } = route.request().postDataJSON()
      opens.push(town)
      return route.fulfill({ json: { town, automatic: true, token: 'one' } })
    })
    await page.goto('/')
    await page.getByLabel('Find a town').fill('Seborga')
    await page.getByRole('button', { name: 'Inspect Seborga' }).click({ timeout: 50000 })
    await expect(page.getByText('Fetching one month of weather for the selected cell.')).toBeVisible()
    await page.getByRole('button', { name: '2021–2025' }).click()
    await expect(page.getByRole('region', { name: 'Town detail' })).toContainText('1.20 days')
    expect(opens).toEqual(['3166848'])
  })
}

test('show interrupted progress on launch and require explicit resume', async ({ page }) => {
  let state = 'paused'
  const actions: string[] = []
  await page.route('**/api/downloads/**', (route) => {
    const action = new URL(route.request().url()).pathname.split('/').pop()!
    if (action !== 'status') actions.push(action)
    if (action === 'resume') state = 'complete'
    if (action === 'discard') state = 'idle'
    return route.fulfill({
      json: {
        id: 'interrupted',
        state,
        total: 62,
        written: state === 'paused' ? 31 : 62,
        remaining: state === 'paused' ? 31 : 0,
        queued: 0,
        active: 0,
        failed: 0,
        attempts: 1,
        retries: 0,
        periods: [],
        cells: 1,
      },
    })
  })
  await page.goto('/')
  await expect(page.getByText('Weather download · paused')).toBeVisible()
  expect(actions).toEqual([])
  await page.getByRole('button', { name: 'Resume download' }).click()
  await expect(page.getByText('Weather download · complete')).toBeVisible()
  await page.getByRole('button', { name: 'Dismiss progress' }).click()
  await expect(page.getByText(/Weather download ·/)).not.toBeVisible()
  expect(actions).toEqual(['resume', 'discard'])
})

if (!process.env.SUNWARD_STUDY) {
  test('retry a controlled Tuks outage end to end and reuse the published month', async ({ page }) => {
    test.setTimeout(35000)
    const opens: boolean[] = []
    page.on('response', async (reply) => {
      if (reply.url().endsWith('/api/downloads/open')) opens.push((await reply.json()).automatic)
    })
    await page.route('https://tile.openstreetmap.org/**', (route) =>
      route.fulfill({ contentType: 'image/png', body: tileImage }),
    )
    await page.goto('/')
    await page.getByText('Stay and dates', { exact: true }).click()
    await page.getByRole('button', { name: 'January', exact: true }).click()
    await page.getByRole('button', { name: 'December', exact: true }).click()
    await page.getByLabel('First year').fill('2025')
    await page.getByRole('button', { name: 'Apply dates' }).click()
    await page.getByRole('button', { name: 'Show map' }).click()
    await expect(page.getByText('Map ready', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Inspect Seborga' }).click()
    await expect(page.getByText('Weather download · failed')).toBeVisible({ timeout: 8000 })
    await expect(page.getByText(/3 attempts including 2 retries/)).toBeVisible()
    await expect(page.getByText('Map ready', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Retry weather' }).click()
    await expect(page.getByText('Weather download · complete')).toBeVisible()
    await expect(page.getByRole('region', { name: 'Town detail' })).toContainText('31/31 valid days')
    await page.getByRole('button', { name: 'Inspect Sanremo' }).click()
    await expect.poll(() => opens).toEqual([true, false])
    await expect(page.getByText(/4 attempts including 2 retries/)).toBeVisible()
  })
}
