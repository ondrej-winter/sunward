import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:18765'
export default defineConfig({
  testDir: 'e2e',
  use: { channel: 'chromium', baseURL, screenshot: 'only-on-failure' },
  webServer: {
    command: 'cd .. && .venv/bin/sunward explore --no-browser --port 18765',
    url: baseURL,
    env: { OPEN_METEO_BASE_URL: '' },
  },
})
