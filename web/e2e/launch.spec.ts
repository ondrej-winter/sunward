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
