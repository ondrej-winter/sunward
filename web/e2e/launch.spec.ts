import { test, expect } from '@playwright/test'

for (const width of [390, 1440]) {
  test('open local study at ' + width, async ({ page, baseURL }) => {
    const errors: string[] = []
    page.on('pageerror', (e) => errors.push(e.message))
    page.on('console', (e) => {
      if (e.type() === 'error') errors.push(e.text())
    })
    page.on('request', (r) => {
      if (!r.url().startsWith(baseURL + '/')) errors.push(r.url())
    })
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/')
    await expect(page.getByText('Sunward', { exact: true })).toBeVisible()
    await expect(page.getByRole('banner').getByRole('status')).toContainText(
      /31 of 31 days|December data missing/,
    )
    expect(await page.locator('body').evaluate((el) => el.scrollWidth)).toBeLessThanOrEqual(width)
    expect(errors).toEqual([])
  })
}

test('operate compact settings and return to the town after inspection', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  const settings = page.getByRole('button', { name: 'Search settings' })
  await expect(settings).toHaveAttribute('aria-expanded', 'false')
  await settings.focus()
  await page.keyboard.press('Enter')
  await expect(settings).toHaveAttribute('aria-expanded', 'true')
  await page.keyboard.press('Tab')
  await expect(page.locator('summary').first()).toBeFocused()
  await page.keyboard.press('Space')
  await expect(page.getByLabel('Stay type')).toBeVisible()
  await page.getByText('Rules and preferences', { exact: true }).click()
  await page.getByRole('button', { name: 'Add rule' }).click()
  await expect(page.getByLabel('Rule target', { exact: true })).toBeVisible()
  await page.setViewportSize({ width: 320, height: 750 })
  expect(await page.locator('body').evaluate((body) => body.scrollWidth)).toBeLessThanOrEqual(320)
  await settings.click()
  await page.getByLabel('Find a town').fill('Sanremo')
  const row = page.getByRole('row', { name: /Sanremo/ })
  await expect(row).toBeVisible({ timeout: 60000 })
  const inspect = row.getByRole('button', { name: 'Inspect Sanremo' })
  await inspect.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('region', { name: 'Town detail' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(inspect).toBeFocused()
  await page.setViewportSize({ width: 1280, height: 850 })
  await expect(settings).toBeHidden()
  await expect(page.getByLabel('Stay type')).toBeVisible()
  expect(errors).toEqual([])
})

test('recover from a failed search without losing the town filter', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.route('**/api/results', (route) =>
    route.fulfill({ status: 503, json: { detail: 'Study unavailable' } }),
  )
  await page.goto('/')
  const field = page.getByLabel('Find a town')
  await field.fill('Sanremo')
  const alert = page.getByRole('alert').filter({ hasText: 'Study unavailable' })
  await expect(alert).toBeVisible()
  expect(await page.locator('body').evaluate((body) => body.scrollWidth)).toBeLessThanOrEqual(390)
  await page.unroute('**/api/results')
  await alert.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByRole('row', { name: /Sanremo/ })).toBeVisible({ timeout: 60000 })
  await expect(field).toHaveValue('Sanremo')
  await expect(alert).toBeHidden()
})
