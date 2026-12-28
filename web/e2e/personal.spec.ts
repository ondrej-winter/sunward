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

if (!process.env.SUNWARD_STUDY) {
  test('personal data stays in this browser and only new searches take new defaults', async ({
    page,
    browser,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (e) => errors.push(e.message))
    page.on('console', (m) => {
      if (m.type() === 'error') errors.push(m.text())
    })
    page.on('request', (r) => {
      if (/\/api\/(defaults|personal)/.test(r.url()) || r.postData()?.includes('Private trip'))
        errors.push(r.url())
    })
    await page.goto('/')
    const personal = page.getByText('Saved searches and favourites', { exact: true })
    const town = page.getByRole('button', { name: 'Inspect Sanremo' })
    await town.click()
    await personal.click()
    await page.getByLabel('Search name').fill('Private trip')
    await page.getByRole('button', { name: 'Save new search' }).click()
    await expect(page.getByText('Saved Private trip.')).toBeVisible()
    await page.getByLabel('Favourite name').fill('My coast')
    await page.getByRole('button', { name: /Save favourite/ }).click()
    await expect(page.getByText('Saved My coast.')).toBeVisible()
    await page.getByText('Search area', { exact: true }).click()
    await page.getByLabel('Countries to exclude').selectOption(['IT'])
    await page.getByRole('button', { name: 'Save exclusions as defaults' }).click()
    await expect(page.getByText('Default exclusions saved.')).toBeVisible()
    await expect(town).toBeVisible()
    await page.reload()
    await expect(page.getByText(/Excluding .*Italy/)).toBeVisible()
    await expect(town).toHaveCount(0)
    await personal.click()
    await expect(page.getByRole('button', { name: 'My coast', exact: true })).toBeVisible()
    const other = await browser.newPage()
    await other.goto(page.url())
    await expect(other.getByRole('button', { name: 'Inspect Sanremo' })).toBeVisible()
    await other.getByText('Saved searches and favourites', { exact: true }).click()
    await expect(other.getByRole('button', { name: /Private trip|My coast/ })).toHaveCount(0)
    await other.close()
    await page.getByRole('button', { name: 'Private trip', exact: true }).click()
    await expect(town).toBeVisible()
    await personal.click()
    await page.getByLabel('Search name').fill('New label')
    await page.getByRole('button', { name: 'Update search' }).click()
    await page.getByRole('button', { name: 'Remove New label' }).click()
    await page.getByRole('button', { name: 'Remove My coast' }).click()
    await page.reload()
    await personal.click()
    await expect(page.getByRole('button', { name: /Private trip|My coast|New label/ })).toHaveCount(0)
    expect(errors).toEqual([])
  })

  test('blocked storage keeps search usable on mobile and reports unsaved changes', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await page.addInitScript(() =>
      Object.defineProperty(window, 'localStorage', {
        get() {
          throw new DOMException('blocked', 'SecurityError')
        },
      }),
    )
    await page.goto('/')
    await expect(page.getByRole('button', { name: 'Inspect Sanremo' })).toBeVisible()
    await page.getByRole('button', { name: 'Search settings' }).click()
    await page.getByText('Saved searches and favourites', { exact: true }).click()
    await page.getByLabel('Search name').fill('Blocked')
    await page.getByRole('button', { name: 'Save new search' }).click()
    await expect(page.getByText(/Could not save/)).toBeVisible()
    await expect(page.getByText('Saved Blocked.')).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  })
}

if (!process.env.SUNWARD_STUDY) {
  test('preserve unknown records and keep previous searches when storage fills up', async ({ page }) => {
    await page.goto('/')
    const personal = page.getByText('Saved searches and favourites', { exact: true })
    await personal.click()
    await page.getByText('Rules and preferences', { exact: true }).click()
    await page.getByRole('button', { name: 'Add rule' }).click()
    await page.getByLabel('Rule target', { exact: true }).fill('42')
    await page.getByRole('button', { name: 'Apply rules' }).click()
    await page.getByLabel('Search name').fill('Current')
    await page.getByRole('button', { name: 'Save new search' }).click()
    await expect(page.getByText('Saved Current.')).toBeVisible()
    const before = await page.evaluate(() => {
      localStorage.setItem('sunward.v1.item.search.broken', '{')
      localStorage.setItem('sunward.v1.excluded', '{}')
      const future = JSON.stringify({
        id: 'future',
        kind: 'search',
        label: '<b>Future</b>',
        payload: { version: 2 },
      })
      localStorage.setItem('sunward.v1.item.search.future', future)
      return future
    })
    await page.reload()
    await expect(page.getByRole('button', { name: 'Inspect Sanremo' })).toBeVisible()
    await personal.click()
    await expect(page.getByText('<b>Future</b> · Unsupported version preserved')).toBeVisible()
    await expect(page.getByText('Unreadable item · Unsupported version preserved')).toBeVisible()
    await page.evaluate(() => {
      Storage.prototype.setItem = () => {
        throw new DOMException('Full', 'QuotaExceededError')
      }
    })
    await page.getByLabel('Search name').fill('Failed')
    await page.getByRole('button', { name: 'Save new search' }).click()
    await expect(page.getByText(/Could not save/)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Current', exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Failed', exact: true })).toHaveCount(0)
    await page.getByRole('button', { name: 'Current', exact: true }).click()
    await page.getByText('Rules and preferences', { exact: true }).click()
    await expect(page.getByLabel('Rule target', { exact: true })).toHaveValue('42')
    expect(await page.evaluate(() => localStorage.getItem('sunward.v1.item.search.future'))).toBe(before)
  })

  test('a stale search cannot overwrite edits from another tab', async ({ page, context }) => {
    await page.goto('/')
    const personal = page.getByText('Saved searches and favourites', { exact: true })
    await personal.click()
    await page.getByLabel('Search name').fill('Original')
    await page.getByRole('button', { name: 'Save new search' }).click()
    await expect(page.getByText('Saved Original.')).toBeVisible()
    const other = await context.newPage()
    await other.goto('/')
    const panel = other.getByText('Saved searches and favourites', { exact: true })
    await panel.click()
    await other.getByRole('button', { name: 'Original', exact: true }).click()
    await panel.click()
    await other.getByLabel('Search name').fill('Updated')
    await other.getByRole('button', { name: 'Update search' }).click()
    await expect(page.getByRole('button', { name: 'Updated', exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Update search' }).click()
    await expect(page.getByText(/Saved item changed/)).toBeVisible()
    await page.reload()
    await personal.click()
    await expect(page.getByRole('button', { name: 'Updated', exact: true })).toBeVisible()
  })
}
