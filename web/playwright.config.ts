import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:18765'
export default defineConfig({
  workers: 1,
  testDir: 'e2e',
  use: { channel: 'chromium', baseURL, screenshot: 'only-on-failure' },
  webServer: {
    command: 'cd .. && .venv/bin/python -m tests.explorer_server',
    url: baseURL,
    env: { OPEN_METEO_BASE_URL: '' },
  },
})
