export const usd = (n: number, dp = 0) =>
  n.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: dp })

export const pct = (n: number, dp = 1) =>
  `${(n * 100).toFixed(dp)}%`

export const signedPct = (n: number, dp = 1) =>
  `${n >= 0 ? '+' : ''}${(n * 100).toFixed(dp)}%`

export const num = (n: number, dp = 2) =>
  n.toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp })

export const mktcap = (n: number | null | undefined) => {
  if (!n || n <= 0) return '—'
  if (n >= 1e12) return `$${(n / 1e12).toFixed(2)}T`
  if (n >= 1e9) return `$${(n / 1e9).toFixed(1)}B`
  if (n >= 1e6) return `$${(n / 1e6).toFixed(0)}M`
  return `$${n.toFixed(0)}`
}
