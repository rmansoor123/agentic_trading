export const usd = (n: number, dp = 0) =>
  n.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: dp })

export const pct = (n: number, dp = 1) =>
  `${(n * 100).toFixed(dp)}%`

export const signedPct = (n: number, dp = 1) =>
  `${n >= 0 ? '+' : ''}${(n * 100).toFixed(dp)}%`

export const num = (n: number, dp = 2) =>
  n.toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp })
