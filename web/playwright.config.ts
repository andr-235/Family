import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  use: {
    ...devices['Pixel 7'],
    baseURL: process.env.FAMILY_E2E_ORIGIN,
    reducedMotion: 'reduce',
  },
})
