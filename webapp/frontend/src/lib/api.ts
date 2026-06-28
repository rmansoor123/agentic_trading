// Typed client for the FastAPI backend. All calls go through /api (vite-proxied).

export interface Meta {
  universe_asof: string
  history_range: string
  vendor: string
  benchmark_symbol: string
  survivorship_biased: boolean
  last_validated_at: string | null
}

export interface Strategy {
  name: string
  label: string
  description: string
  params: Record<string, number>
}

export interface Recommendation {
  ticker: string
  name: string
  sector: string
  direction: 'BUY' | 'SELL' | 'HOLD'
  rank: number
  score: number
  contributions: Record<string, number>
  current_price: number
  suggested_weight: number
  suggested_dollars: number
  stop: number | null
  recent_return: number
}

export interface DailyReport {
  as_of: string
  summary: string
  risk_status: string
  survivorship_biased: boolean
  recommendations: Recommendation[]
}

export interface ScorecardData {
  cagr: number
  sharpe: number
  sortino: number
  max_drawdown: number
  win_rate: number
  profit_factor: number
  avg_win: number
  avg_loss: number
  exposure: number
  turnover: number
  net_return: number
  num_trades: number
  benchmark_return: number
  verdict: string
}

export interface CurvePoint { date: string; equity: number }
export interface DrawdownPoint { date: string; drawdown: number }
export interface Trade {
  date: string; ticker: string; side: string
  shares: number; price: number; commission: number
}

export interface BacktestResult {
  strategy: string
  equity_curve: CurvePoint[]
  drawdown_curve: DrawdownPoint[]
  benchmark_curve: CurvePoint[]
  scorecard: ScorecardData
  costs: { total_costs: number; num_trades: number }
  trades: Trade[]
}

export interface BacktestRequest {
  strategy: string
  params: Record<string, number>
  top_n: number
  start: string
  end: string
  account_value: number
  commission_bps: number
}

export interface JournalRow {
  as_of: string; ticker: string; direction: string
  score: number; suggested_weight: number; entry_ref_price: number; stop: number | null
}

export interface Outcome {
  as_of: string; ticker: string; direction: string
  forward_return: number; benchmark_return: number; excess_return: number; worked: boolean
}

export interface LiveScorecard {
  num_evaluated: number
  win_rate: number
  avg_excess_return: number
  avg_forward_return: number
  expected_win_rate: number
  divergence: boolean
  note: string
  outcomes: Outcome[]
}

class ApiError extends Error {
  detail: string
  constructor(detail: string) { super(detail); this.detail = detail }
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(`/api${path}`)
  if (!r.ok) throw new ApiError((await r.json().catch(() => ({}))).detail || r.statusText)
  return r.json()
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`/api${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new ApiError((await r.json().catch(() => ({}))).detail || r.statusText)
  return r.json()
}

const qs = (params: Record<string, string | number>) =>
  '?' + new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])).toString()

export const api = {
  meta: () => get<Meta>('/meta'),
  dates: () => get<string[]>('/dates'),
  strategies: () => get<Strategy[]>('/strategies'),
  today: (as_of: string, account_value = 100000) =>
    get<DailyReport>('/today' + qs({ as_of, account_value })),
  backtest: (req: BacktestRequest) => post<BacktestResult>('/backtest', req),
  scorecard: (p: { strategy: string; top_n: number; start: string; end: string }) =>
    get<ScorecardData>('/scorecard' + qs(p)),
  paperRecord: (as_of: string) => post<{ recorded: string; rows: number }>(
    '/paper/record' + qs({ as_of }), {}),
  paperJournal: () => get<JournalRow[]>('/paper/journal'),
  paperLivescorecard: () => get<LiveScorecard>('/paper/livescorecard'),
}
