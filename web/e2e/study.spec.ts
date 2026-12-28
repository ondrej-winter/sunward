import { test, expect } from '@playwright/test'

test('latest window wins while a previous response is pending', async ({ page }) => {
  let release!: () => void
  const gate = new Promise<void>((resolve) => {
    release = resolve
  })
  // A completed job from a previous session must not restart this search.
  await page.route('**/api/downloads/status', (route) =>
    route.fulfill({
      json: {
        id: 'previous',
        state: 'complete',
        total: 31,
        written: 31,
        remaining: 0,
        queued: 0,
        active: 0,
        failed: 0,
      },
    }),
  )
  const responses: string[] = []
  await page.route('**/api/results*', async (route) => {
    const years = Number(route.request().postDataJSON().years)
    if (years === 9) await gate
    responses.push(String(years))
    await route.fulfill({
      json: {
        result: String(years),
        total: 1,
        cells: 1,
        ranked: 1,
        rows: [
          {
            id: '3167777',
            name: 'Sanremo',
            country: 'IT',
            cell: 'ecmwf_ifs:o1280:656:57',
            rank: 1,
            value: years,
            days: years * 31,
            occurrences: years,
            zero_daylight: 0,
          },
        ],
      },
    })
  })
  await page.goto('/')
  await page.getByRole('button', { name: '2021–2025' }).click({ timeout: 3000 })
  await expect(page.getByRole('row', { name: /Sanremo/ })).toContainText('5.00')
  release()
  await expect.poll(() => responses).toEqual(['5', '9'])
  await expect(page.getByRole('row', { name: /Sanremo/ })).toContainText('5.00')
})

if (process.env.SUNWARD_STUDY) {
  test('browse both actual windows and use the keyboard to find a reference', async ({ page }) => {
    test.setTimeout(90000)
    const errors: string[] = []
    page.on('pageerror', (e) => errors.push(e.message))
    page.on('console', (e) => {
      if (e.type() === 'error') errors.push(e.text())
    })
    await page.goto('/')
    await expect(page.getByText('77,099 towns')).toBeVisible({ timeout: 60000 })
    await expect(page.getByText(/30,284 of 30,401/)).toBeVisible()
    await page.screenshot({ path: 'test-results/desktop.png' })
    await page.getByRole('button', { name: 'Next page' }).click()
    await expect(page.getByText('31–60')).toBeVisible()
    await page.getByLabel('Sort results').selectOption('name')
    await expect(page.getByText('1–30')).toBeVisible()
    const field = page.getByLabel('Find a town')
    await field.focus()
    await page.keyboard.type('Sanremo')
    const row = page.getByRole('row', { name: /Sanremo/ })
    await expect(row).toContainText('1.22')
    await expect(page.getByText('1 town', { exact: true })).toBeVisible({ timeout: 1500 })
    await page.getByRole('button', { name: '2021–2025' }).click()
    await expect(row).toContainText('1.20')
    await page.setViewportSize({ width: 390, height: 844 })
    await page.screenshot({ path: 'test-results/phone.png' })
    expect(await page.locator('body').evaluate((el) => el.scrollWidth)).toBeLessThanOrEqual(390)
    await field.fill('Verkhniy Tagil')
    await expect(page.getByText(/Verkhniy Tagil.*cell outside archive/i)).toBeVisible({ timeout: 2000 })
    await field.fill('Uncatalogued-town-0000')
    await expect(page.getByText(/not in the available catalogue/i)).toBeVisible({ timeout: 2000 })
    expect(errors).toEqual([])
  })
}

if (process.env.SUNWARD_STUDY_GEONAMES && process.env.SUNWARD_STUDY) {
  test('apply countries to this search and persist exclusions separately', async ({ page }) => {
    test.setTimeout(90000)
    await page.goto('/')
    await page.getByText('Search area', { exact: true }).click({ timeout: 30000 })
    await page.getByLabel('Countries to include').selectOption(['FR'])
    await page.getByLabel('Countries to exclude').selectOption(['ES'])
    await page.getByRole('button', { name: 'Apply area' }).click()
    await expect(page.getByText('France · Excluding Spain')).toBeVisible({ timeout: 30000 })
    await page.getByText('Search area', { exact: true }).click()
    await page.getByRole('button', { name: 'Save exclusions as defaults' }).click()
    await expect(page.getByText('Default exclusions saved.')).toBeVisible()
    await page.reload()
    await expect(page.getByText('Europe · Excluding Spain')).toBeVisible({ timeout: 30000 })
    await page.getByText('Search area', { exact: true }).click()
    await page.getByLabel('Countries to exclude').selectOption(['ES', 'FR'])
    await page.getByRole('button', { name: 'Save exclusions as defaults' }).click()
    await expect(page.getByText('Default exclusions saved.')).toBeVisible()
  })
}

if (process.env.SUNWARD_STUDY) {
  test('apply a period measure and edit a same-day conjunction', async ({ page }) => {
    test.setTimeout(90000)
    await page.goto('/')
    await page.getByText('Weather measure', { exact: true }).click({ timeout: 3000 })
    await page.getByLabel('Period measure').selectOption('precipitation_mm')
    await page.getByRole('button', { name: 'Apply measure' }).click()
    await expect(page.getByRole('columnheader', { name: /Precipitation.*mm/ })).toBeVisible({
      timeout: 40000,
    })
    await page.getByText('Weather measure', { exact: true }).click()
    await page.getByLabel('Period measure').selectOption('combined_days')
    await page.getByRole('button', { name: 'Add condition' }).click()
    await page.getByLabel('Daily field 4').selectOption('low')
    await page.getByLabel('Threshold 4').fill('8')
    await page.getByRole('button', { name: 'Apply measure' }).click()
    await expect(page.getByText('Daily low ≥ 8 °C')).toBeVisible()
  })
}

if (process.env.SUNWARD_STUDY) {
  test('inspect the years that met a target', async ({ page }) => {
    test.setTimeout(90000)
    await page.goto('/')
    await page.getByText('Weather measure', { exact: true }).click()
    await page.getByLabel('Window statistic').selectOption('frequency', { timeout: 2000 })
    await page.getByRole('button', { name: 'Apply measure' }).click()
    await page.getByLabel('Find a town').fill('Sanremo')
    const row = page.getByRole('row', { name: /Sanremo/ })
    await expect(row).toContainText('4/9 · 44.44%', { timeout: 60000 })
    await row.getByText('Annual values').click()
    await expect(row).toContainText('2017, 2020, 2022')
    await expect(row).toContainText('Population deviation')
  })
}

if (process.env.SUNWARD_STUDY) {
  test('judge an annual rule and inspect near misses', async ({ page }) => {
    test.setTimeout(90000)
    await page.goto('/')
    await page.getByText('Rules and preferences', { exact: true }).click({ timeout: 3000 })
    await page.getByRole('button', { name: 'Add rule' }).click()
    await page.getByRole('button', { name: 'Apply rules' }).click()
    await expect(page.getByText('5,909 towns', { exact: true })).toBeVisible({ timeout: 60000 })
    await page.getByRole('button', { name: /Near misses/ }).click()
    await page.getByLabel('Find a town').fill('Sanremo')
    const row = page.getByRole('row', { name: /Sanremo/ })
    await row.getByText('Why this result').click()
    await expect(row).toContainText('Failed')
    await expect(row).toContainText('44.44%')
  })
}

if (process.env.SUNWARD_STUDY) {
  test('compare a candidate with a different reference and its own win threshold', async ({ page }) => {
    test.setTimeout(90000)
    await page.goto('/')
    await page.getByText('Change reference').click({ timeout: 3000 })
    await page.getByLabel('Reference town').fill('Seborga')
    await page.getByRole('button', { name: /Seborga.*3166848/ }).click()
    await page.getByLabel('Find a town').fill('Sanremo')
    await page.getByText('Rules and preferences', { exact: true }).click()
    await page.getByRole('button', { name: 'Add rule' }).click()
    const editor = page.getByRole('group', { name: 'Rule 1' })
    await editor.getByLabel('Compare with').selectOption('wins')
    await editor.getByLabel('Importance').selectOption('high')
    await editor.getByLabel('Rule comparison').selectOption('>')
    await page.getByRole('button', { name: 'Apply rules' }).click()
    const row = page.getByRole('row', { name: /Sanremo/ })
    await row.getByText('Why this result').click({ timeout: 60000 })
    await expect(row).toContainText('0 hits · 9/9')
    await row.getByText('Compare with Seborga').click()
    await expect(row).toContainText('Difference 0.00 days')
  })
}

if (process.env.SUNWARD_STUDY) {
  test('retain a perfect December when January could tie', async ({ page }) => {
    test.setTimeout(120000)
    await page.goto('/')
    await page.getByLabel('Find a town').fill('Sanremo')
    await page.getByText('Rules and preferences', { exact: true }).click()
    await page.getByRole('button', { name: 'Add rule' }).click()
    const editor = page.getByRole('group', { name: 'Rule 1' })
    await editor.getByLabel('Importance').selectOption('high')
    await editor.getByLabel('Rule target', { exact: true }).fill('40')
    await page.getByRole('button', { name: 'Apply rules' }).click()
    await page.getByText('Stay and dates', { exact: true }).click()
    await page.getByRole('button', { name: 'January', exact: true }).click()
    await page.getByRole('button', { name: 'Apply dates' }).click()
    const row = page.getByRole('row', { name: /Sanremo/ })
    await expect(row).toContainText('Possible tie · Jan', { timeout: 90000 })
    await expect(row).toContainText('Best · Dec')
    await page.getByLabel('Sort month').selectOption('1')
    await expect(row).toContainText('1.22')
    await expect(row).toContainText('100.00%')
  })
}

if (process.env.SUNWARD_STUDY) {
  test('inspect shared weather and independent town evidence', async ({ page }) => {
    test.setTimeout(90000)
    await page.goto('/')
    await page.getByLabel('Find a town').fill('Sanremo')
    await page.getByRole('button', { name: 'Inspect Sanremo' }).click({ timeout: 60000 })
    const detail = page.getByRole('region', { name: 'Town detail' })
    await expect(detail).toContainText('2.032 km')
    await expect(detail).toContainText('2025-12-01 – 2025-12-31')
    await expect(detail).toContainText('1.22 days')
    await detail.getByRole('button', { name: 'Seborga, IT' }).click()
    await expect(detail).toContainText('5.242 km')
    await expect(detail).toContainText('1.22 days')
    await expect(detail).toContainText('Predicted match')
  })
}

if (!process.env.SUNWARD_STUDY) {
  test('saving exclusions affects the next search and leaves the current one intact', async ({ page }) => {
    await page.goto('/')
    await page.getByText('Search area', { exact: true }).click()
    await page.getByLabel('Countries to exclude').selectOption(['IT', 'ES', 'FR'])
    await page.getByRole('button', { name: 'Save exclusions as defaults' }).click()
    await expect(page.getByText('Default exclusions saved.')).toBeVisible()
    await page.getByLabel('Find a town').fill('Sanremo')
    await expect(page.getByRole('button', { name: 'Inspect Sanremo' })).toBeVisible()
    await page.reload()
    await expect(page.getByText('No towns in the applied search area.')).toBeVisible()
  })
}
