// Playwright smoke for the Analyze page.
//
// Not yet wired into CI: this repo has no Playwright harness installed. To run:
//   npm i -D @playwright/test && npx playwright install chromium
//   # start the backend against a demo store and `npm run dev`, then:
//   npx playwright test
//
// Assumes the app is served at http://localhost:5173 with a backend whose store
// contains AAPL (the demo store does).
import { test, expect } from '@playwright/test'

const BASE = process.env.E2E_BASE_URL || 'http://localhost:5173'

test('analyze a ticker → tally + indicator rows render', async ({ page }) => {
  await page.goto(`${BASE}/analyze`)
  await page.getByTestId('ticker-input').fill('AAPL')
  await page.getByRole('button', { name: 'Analyze' }).click()

  // header tally chips
  await expect(page.getByText(/bullish/).first()).toBeVisible()
  // at least one indicator row (RSI is always in the catalog)
  await expect(page.getByText('rsi')).toBeVisible()
})

test('apply a flag screen → results table appears', async ({ page }) => {
  await page.goto(`${BASE}/analyze`)
  await page.getByTestId('cond-name').selectOption('ma_cross')
  await page.getByRole('button', { name: 'Add condition' }).click()
  await page.getByRole('button', { name: 'Run screen' }).click()

  // either a results table or an explicit empty state — both are valid outcomes
  await expect(
    page.getByTestId('screen-results').or(page.getByText(/No tickers match/)),
  ).toBeVisible()
})
