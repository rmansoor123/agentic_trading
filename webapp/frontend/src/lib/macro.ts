export const LABEL_TONE = { 'risk-on': 'green', mixed: 'amber', 'risk-off': 'red' } as const
export function pct(x: number | null | undefined, digits = 1): string {
  return x == null ? '—' : `${x >= 0 ? '+' : ''}${(x * 100).toFixed(digits)}%`
}
export function tone(x: number | null | undefined): string {
  return x == null ? 'text-gray-400' : x > 0 ? 'text-emerald-700' : x < 0 ? 'text-red-700' : 'text-gray-600'
}
