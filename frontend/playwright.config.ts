import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  use: {
    ...devices['Desktop Chrome'],
    baseURL: process.env.SIGES_E2E_URL ?? 'http://127.0.0.1:5173',
    channel: process.env.SIGES_E2E_BROWSER ?? 'chromium',
    trace: 'retain-on-failure',
  },
})
