import { test, expect } from '@playwright/test'

if (process.env.SUNWARD_STUDY) {
  test('save and restore the December example offline after changing exclusions', async ({ page }) => {
    test.setTimeout(150000)
    page.setDefaultTimeout(10000)
    const weather: string[] = []
    await page.route('https://meteo.tuks.cz/**', (route) => {
      weather.push(route.request().url())
      return route.abort()
    })
    await page.route('https://tile.openstreetmap.org/**', (route) => route.abort())
    await page.goto('/')
    await page.getByText('Rules and preferences', { exact: true }).click()
    const add = page.getByRole('button', { name: 'Add rule' })
    await add.click()
    for (const [i, measure, op] of [
      [2, 'sunshine_hours', '>'],
      [3, 'precipitation_mm', '<'],
    ] as const) {
      await add.click()
      const group = page.getByRole('group', { name: 'Rule ' + i })
      await group.getByLabel('Period measure').selectOption(measure)
      await group.getByLabel('Compare with').selectOption('means')
      await group.getByLabel('Rule comparison').selectOption(op)
      await group.getByLabel('Importance').selectOption('high')
    }
    await page.getByRole('button', { name: 'Apply rules' }).click()
    await expect(page.getByText('5,909 towns', { exact: true })).toBeVisible({ timeout: 65000 })
    const first = page.getByRole('row').nth(1)
    await expect(first).toContainText('100.00%')
    await first.getByRole('button', { name: /Inspect/ }).click()
    const town = await page.getByRole('region', { name: 'Town detail' }).getByRole('heading').innerText()
    await page.getByRole('button', { name: 'Show map' }).click()
    await expect(page.getByText(/Geographic map unavailable/)).toBeVisible()
    const personal = page.getByText('Saved searches and favourites', { exact: true })
    await personal.click()
    await page.getByLabel('Search name').fill('December break')
    await page.getByRole('button', { name: 'Save new search' }).click()
    await expect(page.getByText('Saved December break.')).toBeVisible()
    await page.getByLabel('Favourite name').fill('Top town')
    await page.getByRole('button', { name: /Save favourite/ }).click()
    await expect(page.getByText('Saved Top town.')).toBeVisible()
    const defaults = async (codes: string[]) => {
      await page.getByText('Search area', { exact: true }).click({ timeout: 45000 })
      await page.getByLabel('Countries to exclude').selectOption(codes)
      await page.getByRole('button', { name: 'Save exclusions as defaults' }).click()
      await expect(page.getByText('Default exclusions saved.')).toBeVisible()
    }
    await defaults(['IT', 'ES', 'FR'])
    await page.reload()
    await personal.click()
    await page.getByRole('button', { name: 'December break', exact: true }).click()
    await expect(page.getByText('5,909 towns', { exact: true })).toBeVisible({ timeout: 65000 })
    await expect(first).toContainText('100.00%')
    await expect(page.getByRole('region', { name: 'Town detail' }).getByRole('heading')).toHaveText(town)
    await expect(page.getByText(/Geographic map unavailable/)).toBeVisible()
    await expect(page.getByText(/data changed/)).not.toBeVisible()
    await defaults(['ES', 'FR'])
    await personal.click()
    await page.getByLabel('Search name').fill('Edited trip')
    await page.getByRole('button', { name: 'Update search' }).click()
    await expect(page.getByText('Saved Edited trip.')).toBeVisible()
    await page.getByRole('button', { name: 'Remove Edited trip' }).click()
    await expect(page.getByText('Removed Edited trip.')).toBeVisible()
    await page.getByRole('button', { name: 'Remove Top town' }).click()
    await expect(page.getByText('Removed Top town.')).toBeVisible()
    expect(weather).toEqual([])
  })
}

if (process.env.SUNWARD_STUDY) {
  test('restore separate months and independent comparison methods', async ({ page }) => {
    test.setTimeout(150000)
    page.setDefaultTimeout(10000)
    await page.goto('/')
    await page.getByLabel('Find a town').fill('Sanremo')
    await page.getByText('Stay and dates', { exact: true }).click()
    await page.getByRole('button', { name: 'January', exact: true }).click()
    await page.getByRole('button', { name: 'Apply dates' }).click()
    await page.getByText('Rules and preferences', { exact: true }).click()
    for (const [i, measure, method] of [
      [1, 'sunshine_hours', 'means'],
      [2, 'precipitation_mm', 'wins'],
    ] as const) {
      await page.getByRole('button', { name: 'Add rule' }).click()
      const group = page.getByRole('group', { name: 'Rule ' + i })
      await group.getByLabel('Period measure').selectOption(measure)
      await group.getByLabel('Compare with').selectOption(method)
      await group.getByLabel('Rule comparison').selectOption('>=')
      await group.getByLabel('Importance').selectOption('medium')
      if (i === 2) await group.getByLabel('Win frequency', { exact: true }).fill('65')
    }
    await page.getByRole('button', { name: 'Apply rules' }).click()
    const row = page.getByRole('row', { name: /Sanremo/ })
    await expect(row).toContainText('Possible tie · Jan', { timeout: 85000 })
    const personal = page.getByText('Saved searches and favourites', { exact: true })
    await personal.click()
    await page.getByLabel('Search name').fill('Mixed')
    await page.getByRole('button', { name: 'Save new search' }).click()
    await expect(page.getByText('Saved Mixed.')).toBeVisible()
    await page.reload()
    await personal.click()
    await page.getByRole('button', { name: 'Mixed', exact: true }).click()
    await expect(row).toContainText('Best · Dec', { timeout: 60000 })
    await expect(row).toContainText('Possible tie · Jan')
    await expect(row).toContainText('100.00%')
    await page.getByText('Rules and preferences', { exact: true }).click()
    await expect(page.getByRole('group', { name: 'Rule 1' }).getByLabel('Compare with')).toHaveValue('means')
    await expect(page.getByRole('group', { name: 'Rule 2' }).getByLabel('Compare with')).toHaveValue('wins')
    await expect(page.getByLabel('Win frequency', { exact: true })).toHaveValue('65')
  })
}
