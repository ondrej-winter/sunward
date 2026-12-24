import { test, expect } from '@playwright/test'

import { tileImage } from './tiles'
const tiles = 'https://tile.openstreetmap.org/'
if (process.env.SUNWARD_LIVE_MAP) {
  test('live interactive basemap uses the normal browser cache and visible credit', async ({
    page,
    baseURL,
  }) => {
    const log: string[] = []
    page.on('console', (message) => {
      if (message.type() === 'error') log.push(message.text())
      if (message.text().startsWith('Map issue')) console.log(message.text())
    })
    page.on('pageerror', (e) => log.push(e.message))
    await page.goto('/')
    const tile = page.waitForResponse((r) => r.url().startsWith(tiles), { timeout: 12000 })
    await page.getByRole('button', { name: 'Show map' }).click({ timeout: 3000 })
    const response = await tile.catch(() => {
      throw Error(log.join(', ') || 'No raster response')
    })
    const headers = await response.request().allHeaders()
    console.log(
      response.status(),
      response.url(),
      headers['referer'],
      headers['user-agent'],
      response.headers()['cache-control'],
    )
    expect(response.ok()).toBe(true)
    expect(response.url()).toMatch(/^https:\/\/tile\.openstreetmap\.org\/\d+\/\d+\/\d+\.png$/)
    expect(headers['referer']).toBe(baseURL + '/')
    expect(headers['user-agent']).toContain('Mozilla')
    expect(headers['cache-control']).toBeUndefined()
    expect(headers.pragma).toBeUndefined()
    await expect(page.getByText('Map ready', { exact: true })).toBeVisible({ timeout: 15000 })
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 900 })
      const credit = page.getByRole('link', { name: '© OpenStreetMap contributors' })
      await expect(credit).toBeVisible()
      await expect(credit).toHaveAttribute('href', 'https://www.openstreetmap.org/copyright')
      await page
        .getByRole('region', { name: 'Geographic map', exact: true })
        .screenshot({ path: 'test-results/live-' + width + '.png' })
    }
  })
}
if (process.env.SUNWARD_STUDY) {
  test('retain cached comparison during an independent map outage and retry', async ({ page }) => {
    test.setTimeout(90000)
    let blocked = true
    await page.route(tiles + '**', (route) =>
      blocked ? route.abort() : route.fulfill({ contentType: 'image/png', body: tileImage }),
    )
    await page.goto('/')
    await page.getByRole('button', { name: 'Show map' }).click({ timeout: 3000 })
    await expect(page.getByText(/Geographic map unavailable/)).toBeVisible()
    await page.getByLabel('Find a town').fill('Seborga')
    await page.getByText('Compare with Sanremo', { exact: true }).click({ timeout: 50000 })
    await expect(page.getByText(/Difference 0.00 days/)).toBeVisible()
    blocked = false
    await page.getByRole('button', { name: 'Retry map' }).click()
    await expect(page.getByText('Map ready', { exact: true })).toBeVisible()
  })
}

if (process.env.SUNWARD_STUDY) {
  test('link automatic and forced layers to one result and apply bounds explicitly', async ({ page }) => {
    test.setTimeout(90000)
    page.setDefaultTimeout(7000)
    const errors: string[] = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.route(tiles + '**', (route) => route.fulfill({ contentType: 'image/png', body: tileImage }))
    await page.goto('/')
    await page.getByRole('button', { name: 'Show map' }).click()
    const map = page.getByRole('region', { name: 'Geographic map', exact: true })
    await expect(map.getByText('Regional heatmap · Eligible')).toBeVisible()
    await expect(map.getByText(/contributing cells · .* unavailable. Blank/)).toBeVisible({ timeout: 50000 })
    await map.screenshot({ path: 'test-results/regional.png' })
    for (const mode of ['cell', 'town', 'region', 'auto']) {
      await map.getByLabel('Layer', { exact: true }).selectOption(mode)
      await expect(map.getByText(/contributing cells · .* unavailable. Blank/)).toBeVisible()
    }
    await page.getByLabel('Find a town').fill('Sanremo')
    await page.getByRole('button', { name: 'Inspect Sanremo' }).click()
    await expect(map.getByText('Town markers · Eligible')).toBeVisible()
    await expect(map.getByText('Selected · Sanremo, IT')).toBeVisible()
    await page.getByLabel('Find a town').fill('')
    await map.getByLabel('Colour by').selectOption('delta')
    await expect(map.getByText(/− Sanremo/)).toBeVisible()
    await map.getByText('Visible samples as text').click()
    await map.getByRole('button', { name: /Seborga/ }).click()
    await expect(page.getByRole('region', { name: 'Town detail' })).toContainText('5.242 km')
    await map.getByText('Visible samples as text').click()
    await map.screenshot({ path: 'test-results/coast.png' })
    await map.getByRole('button', { name: /Zoom out/ }).click()
    await expect(map.getByText('Zoom 9.0', { exact: true })).toBeVisible()
    await map.getByRole('button', { name: /Zoom out/ }).click()
    await expect(map.getByText('Native cells · Eligible')).toBeVisible()
    await expect(page.getByText('77,099 towns', { exact: true })).toBeVisible()
    await map.getByRole('button', { name: 'Apply visible area' }).click()
    await expect(page.getByRole('button', { name: 'Clear bounds' })).toBeVisible()
    await expect(map.getByText('Selected · Seborga, IT')).toBeVisible({ timeout: 15000 })
    await expect(page.getByText('77,099 towns', { exact: true })).not.toBeVisible()
    await page.getByRole('button', { name: 'Hide map' }).click()
    expect(errors).toEqual([])
  })
}

test('load the map engine on demand and reuse it across toggles', async ({ page }) => {
  const assets: string[] = []
  page.on('request', (r) => {
    if (r.url().includes('/assets/mapEngine-') && r.resourceType() === 'script') assets.push(r.url())
  })
  await page.route(tiles + '**', (route) => route.fulfill({ contentType: 'image/png', body: tileImage }))
  await page.goto('/')
  const show = page.getByRole('button', { name: 'Show map' })
  await expect(show).toBeVisible()
  expect(assets).toHaveLength(0)
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 844 })
    await show.click()
    await expect(page.getByText('Map ready', { exact: true })).toBeVisible()
    await expect(page.getByRole('link', { name: '© OpenStreetMap contributors' })).toBeVisible()
    expect(await page.locator('body').evaluate((body) => body.scrollWidth)).toBeLessThanOrEqual(width)
    await page.getByRole('button', { name: 'Hide map' }).click()
  }
  expect(assets).toHaveLength(1)
})
