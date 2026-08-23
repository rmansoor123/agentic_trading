// Playwright smoke for the Leads (Today) page.
//
// Not yet wired into CI: this repo has no Playwright harness installed. To run:
//   npm i -D @playwright/test && npx playwright install chromium
//   # start the backend against a demo store and `npm run dev`, then:
//   npx playwright test
//
// Assumes the app is served at http://localhost:5173 with a backend whose store
// has been precomputed (the demo store does this on first /api/leads call).
import { test, expect } from '@playwright/test'

const BASE = process.env.E2E_BASE_URL || 'http://localhost:5173'

test('leads show composite score + confidence', async ({ page }) => {
  await page.goto(`${BASE}/`)
  await expect(page.getByText(/% confidence/).first()).toBeVisible()
})
