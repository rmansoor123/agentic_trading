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

// research and journal
export type What = Record<string, [string, string, string]>                 // feature -> group, words, format
export interface JournalRow {
  as_of: string; side: 'buy' | 'short'; ticker: string; name: string; industry: string | null; source: string; kind: 'list' | 'candidate'; n: number | null; stop: number | null; target: number | null; hold: number; exit_date: string | null
  close: number | null; dollars: number | null; grade: string; evidence: string; limits: string[]; known: Record<string, number | null>; recorded_at: string; known_at: string | null
  status: 'waiting' | 'open' | 'closed' | 'no_fill'; days: number; ret: number | null; net: number | null; vs_spy: number | null
}
export interface JournalRule {
  n: number; side: 'buy' | 'short'; name: string; rule: string; grade: string; named: number; takeover: number; written: number; evidence: string; limits: string[]; hold: number; running_all: number
  running: { t: string; name: string; entry: string; out: string | null; so_far: number | null }[]
}
export interface RuleOdds { rows: number; for: number; against: number; for_first: number; against_first: number; best: number; worst: number }
export interface JournalResponse {
  available: boolean; as_of: string; trade_date: string; updated: string; stocks: number; rules: JournalRule[]; rows: JournalRow[]; labels: What
  summary: { source: string; side: 'buy' | 'short'; kind: string; waiting: number; open: number; closed: number; win: number | null; net: number | null; vs_spy: number | null; worst: number | null }[]
  quality?: { source: string; side: 'buy' | 'short'; evenings: number; taken: Chosen; left: Chosen }[]
  quality_since?: string
  passed_over?: { ticker: string; side: 'buy' | 'short'; source: string; rank: number; why: string }[]
  odds: Record<string, RuleOdds> & { all: { up: number; down: number; rows: number } }
}
export interface Chosen { named: number; over: number; ex: number | null }
export interface Sure { mean: number; low: number; high: number; p: number }
export interface WaveList { rows: number; net: number; ex: number; low: number; high: number; p: number; win: number }
export interface WaveCheck { moved: number; both: number; up_share: number; top: number; top_plain: number; potential: Sure | null; plain: Sure | null; direction: Sure | null; lists: { buy: WaveList | null; short: WaveList | null } }
export interface WaveRow { h: number; size: number | 'own'; learn: WaveCheck; check: WaveCheck; shown: ('buy' | 'short')[]; why_potential: { feature: string; weight: number }[]; why_direction: { feature: string; weight: number }[] }
export interface MoveCondition {
  feature: string; end: 'high' | 'low'; rows: number; rise: number; fall: number; lean: number; lean_p: number; ret: number; rise_later: number; fall_later: number; lean_later: number; lean_p_later: number; ret_later: number; held: boolean
}
export interface ProfileCheck { rows: number; from: string; to: string; hit: number; wrong: number; hit_all: number; wrong_all: number; ex_21: number; low_21: number; high_21: number; ex_63: number; low_63: number; high_63: number }
export interface BigMovesResponse {
  available: boolean; year: number; years: number[]; what: What; living_only: string[]; rows: ({ ticker: string; date: string; side: string; industry: string | null } & Record<string, string | number | null>)[]
  study: { sample: Record<'learn' | 'check', [string, string, number]>; base: Record<'learn' | 'check', { rise: number; fall: number }>; market: { state: string; days: number; rise: number; fall: number }[]; conditions: MoveCondition[]
    sides: { buy: { profile: { feature: string; end: string }[]; learn: ProfileCheck; check: ProfileCheck }; short: { profile: unknown[] } } }
  waves: { built?: string; rows?: WaveRow[] }
  database: { endings?: Record<string, number>; known_by_year?: { what: string; year: string; gone: boolean; share: number }[]; built: string; first: string; last: string; rows: number; years: { year: string; rows: number; stocks: number; gone: number; states: Record<string, number[]> }[] }
}
export interface StockDay {
  available: boolean; ticker: string; date: string; sector: string | null; industry: string | null; known: Record<string, number | null>; what: What; seen: number; gap: number | null
  horizons: { h: number; ret: number | null; mkt: number | null; sec: number | null; ind: number | null; mfe: number | null; mae: number | null; vol: number | null; path: number | null; state: string; ok: boolean }[]
  reached: { up: Record<string, number | null>; down: Record<string, number | null> }
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(`/api${path}`)
  if (!r.ok) throw new ApiError((await r.json().catch(() => ({}))).detail || r.statusText)
  return r.json()
}

async function del<T>(path: string): Promise<T> {
  const r = await fetch(`/api${path}`, { method: 'DELETE' })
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

export interface Lead {
  ticker: string
  name: string
  sector: string
  industry: string
  direction: 'BUY' | 'SELL' | 'HOLD'
  // Composite scored fields (present in scored+merged shape from /api/leads)
  composite_score: number
  confidence: number
  agreement: number
  category_scores: Record<string, number>
  top_contributors: { factor: string; value: number }[]
  // Trade-level fields (merged from daily report; optional when ticker absent from report)
  stop?: number | null
  target?: number | null
  suggested_shares?: number
  suggested_dollars?: number
  suggested_weight?: number
  risk_per_share?: number | null
  recent_return?: number
  week52_high?: number | null
  week52_low?: number | null
  week52_pos?: number | null
  volatility_20d?: number
  shares_outstanding?: number
  rationale?: { lines: string[]; synthesis: string } | null
  // Legacy fields (optional — present in older/EngineService shape)
  rank?: number
  score?: number
  score_100?: number
  contributions?: Record<string, number>
  rules?: Record<string, Record<string, number>>
  market_cap: number
  current_price: number
  dollar_volume: number
}

export interface LeadsResponse {
  as_of: string; match_count: number; total_matches?: number; leads: Lead[]
}

export interface LeadFilters {
  mcap_min?: number
  mcap_max?: number
  sectors?: string[]
  direction?: 'all' | 'buy' | 'sell'
  min_score?: number
  min_confidence?: number
  min_price?: number
  min_dollar_volume?: number
  top_n?: number
}

const qs = (params: Record<string, string | number | boolean | undefined>) =>
  '?' + new URLSearchParams(
    Object.entries(params).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)]),
  ).toString()

function leadsQuery(f: LeadFilters): string {
  const p: Record<string, string | number> = {}
  if (f.mcap_min != null) p.mcap_min = f.mcap_min
  if (f.mcap_max != null) p.mcap_max = f.mcap_max
  if (f.sectors && f.sectors.length) p.sectors = f.sectors.join(',')
  if (f.direction && f.direction !== 'all') p.direction = f.direction
  if (f.min_score) p.min_score = f.min_score
  if (f.min_confidence != null) p.min_confidence = f.min_confidence
  if (f.min_price) p.min_price = f.min_price
  if (f.min_dollar_volume) p.min_dollar_volume = f.min_dollar_volume
  if (f.top_n != null) p.top_n = f.top_n
  return Object.keys(p).length ? qs(p) : ''
}

export type Criteria = Record<string, unknown>

export type IndicatorFlag = 'bullish' | 'bearish' | 'neutral'
export type IndicatorCategory = 'trend' | 'volatility' | 'fundamental' | 'relative'

export interface IndicatorRow {
  name: string
  category: IndicatorCategory
  value: number | null
  flag: IndicatorFlag
}

export interface IndicatorTally { bullish: number; bearish: number; neutral: number }

export interface IndicatorReport {
  ticker: string
  as_of: string
  tally: IndicatorTally
  indicators: IndicatorRow[]
}

export interface IndicatorCatalogEntry {
  name: string
  category: IndicatorCategory
  description: string
  thresholds: Record<string, number>
}

export interface ScreenResult { ticker: string; tally: IndicatorTally }

export interface ResearchGate {
  gate: string; metric: string; op: string
  threshold: number; value: number | null; passes: boolean | null
}
export interface ResearchSetup {
  bucket: number; setup: string; horizon: string
  matched: boolean; gates: ResearchGate[]
  failed_count: number; first_failure: string | null
}
export interface ResearchComposite {
  bucket: number; name: string; horizon?: string; ranked: boolean; reason?: string
  score?: number; rank?: number; universe?: number; percentile?: number
  confidence?: number; coverage?: number; agreement?: number; breadth?: number
  categories?: Record<string, number>
  top_factors?: { factor: string; value: number }[]
}
export interface ResearchLevels {
  bucket: number; horizon: string
  entry: number; stop: number; target: number
  rr: number | null; risk_pct: number; risk_atr: number; reward_atr: number
  stop_basis: string; target_basis: string; warning: string | null
}

export interface ResearchZone {
  kind: string; low: number; high: number; anchor: string; note: string | null
}
export interface ResearchZonePlan {
  posture: string
  entry_mid: number; stop_trigger: number; risk_pct: number
  rr_t1: number | null; rr_t2: number | null
  warnings: string[]
  zones: ResearchZone[]
}

export interface ResearchReport {
  ticker: string
  in_universe: boolean
  reason?: string
  as_of?: string
  regime?: string | null
  is_lead: boolean
  profile: {
    close: number | null; sector: string | null; market_cap: number | null
    dollar_volume: number | null; atr_pct: number | null; adr_pct: number | null
    gap_rate: number | null; gap_continuation: number | null
  }
  leads: {
    bucket: number; bucket_name: string; horizon_label: string; setup: string
    direction: string; strength: number; entry: number; stop: number; target: number
    rr: number | null; risk_atr: number | null; reward_atr: number | null
    shares: number | null; risk_dollars: number | null; rationale: string
  }[]
  levels: ResearchLevels[]
  zones: ResearchZonePlan | null
  setups: ResearchSetup[]
  composites: ResearchComposite[]
  metrics: Record<string, number | string | null>
  evidence: {
    available: boolean; note: string
    setups?: { setup: string; closed: number; still_open: number
               hit_rate: number | null; expectancy_R: number | null
               caveat: string | null }[]
  }
}

export interface GlossaryMetric {
  label: string
  group: string
  what: string
  why: string
}

export interface GlossaryParam {
  key: string
  value: number | string | null
  label: string
  why: string
}

export interface GlossarySetup {
  name: string
  thesis: string
  what: string
  gates: string[]
  construction: string
  calibration: string
  refine: string[]
  params: GlossaryParam[]
}

export interface GlossaryBucket {
  id: number
  name: string
  label: string
  style: string
  engine: string
  method: string
  note: string
  min_days: number
  max_days: number | null
  stop_atr: [number, number]
  metrics: string[]
  setups: GlossarySetup[]
  params: GlossaryParam[]
  model: { categories: { name: string; weight: number
                         factors: { metric: string; orientation: number }[] }[] } | null
}

export interface ReferenceLayer { what: string; where: string; detail: string }
export interface ReproduceCommand { label: string; cmd: string }
export interface ReferenceResponse {
  layers: ReferenceLayer[]
  commands: ReproduceCommand[]
}
export interface DecisionsResponse { markdown: string; path?: string; error?: string }

export interface Acronym {
  term: string; expand: string; group: string
  what: string; how: string; example?: string | null
}

export interface GlossaryResponse {
  buckets: GlossaryBucket[]
  metrics: Record<string, GlossaryMetric>
  pipeline: { step: string; what: string; why: string }[]
  composite: { what: string; how: string[]; refine: string[] }
  grid: number[]
  acronyms: Acronym[]
  risk: GlossaryParam[]
  top_n: number | null
}

export interface BucketInfo {
  id: number
  name: string
  label: string
  style: string
  method: string
  engine: string
  lead_count: number
  note: string
}

export interface BucketLead {
  as_of: string
  bucket: number
  bucket_name: string
  horizon_label: string
  ticker: string
  sector: string | null
  setup: string
  direction: string
  strength: number
  entry: number
  stop: number
  target: number
  risk_per_share: number
  reward_per_share: number
  rr: number | null
  risk_atr: number | null
  reward_atr: number | null
  shares: number | null
  position_dollars: number | null
  risk_dollars: number | null
  risk_pct_of_equity: number | null
  atr_pct: number | null
  adr_pct: number | null
  dollar_volume: number | null
  market_cap: number | null
  rationale: string
}

export interface BucketLeadsResponse {
  as_of: string | null
  total: number
  leads: BucketLead[]
  buckets: BucketInfo[]
}

export type Tier = 'High' | 'Medium' | 'Low'
export interface ConvictionParts {
  evidence: number; strength: number; agreement: number; conflicts: number
  fit?: number                       // setup and screen leads only since score version 2
  notes?: string[]; version?: number
}
export interface PlaybookLead {
  as_of: string; ticker: string; sector: string | null; market_cap: number | null
  bucket: number; bucket_name: string | null; horizon_label: string | null
  side: 'long' | 'short'; source: string; kind: 'tested' | 'setup' | 'screen'; kind_label: string
  unproven?: boolean
  setup: string; strength: number; entry: number; stop: number; target: number
  rr: number | null; risk_atr: number | null; reward_atr: number | null; atr_pct: number | null
  hold_bars: number | null; rationale: string | null
  signals: LabSignalPct[]; disagree: string[]
  conviction: number; tier: Tier; conviction_parts: ConvictionParts
  record_n: number; record_mean: number | null; record_days?: number | null
}
export interface PlaybookBucket {
  id: number; name: string; label: string; style: string
  lead_count: number; kinds: Record<string, number>; high: number; unproven?: boolean
}
export interface PlaybookResponse {
  as_of: string | null; side: 'long' | 'short'; universe: LabUniverse; total: number
  leads: PlaybookLead[]; buckets: PlaybookBucket[]
}
export interface FocusLead {
  rank: number; ticker: string; name: string; sector: string | null; market_cap: number | null
  strength: number | null; close: number; stop: number; target: number; dollar_volume: number | null
  why: string[]; also: number[]; report_date: string | null; chart: number[]
}
export interface Headline { date: string; title: string; link: string; takeover: boolean }
export interface RunningStock {
  ticker: string; name: string; industry: string | null; market_cap: number | null
  gain: number; from_high: number; days: number; last: number; chart: number[]
  headline: Headline | null; short_list: boolean
}
export interface RunningResponse {
  available: boolean; as_of: string; count: number; odds: { run: number; run_peers: number; crash: number }
  themes: { theme: string; stocks: RunningStock[] }[]; list_headlines: Record<string, Headline>
}
export type StrategyStatus = 'passed' | 'mixed' | 'failed' | 'can_test' | 'needs_data' | 'out_of_reach'
export interface LibraryResponse {
  count: number; status: Record<StrategyStatus, string>
  groups: { group: string; strategies: { name: string; how: string; who: string; hold: string; source: string; status: StrategyStatus; ours: string }[] }[]
}
export interface MoveLean { n: number; fade: number | null; t: number | null; win: number | null; lean: 'fade' | 'follow' | null; strength: string }
export interface Move {
  ticker: string; name: string; sector: string | null; ret: number; close: number; market_cap: number | null
  reason: string | null; label: string; headline: { date: string; title: string; link: string } | null
  found?: { label: string; headline: { date: string; title: string; link: string } | null }
  evidence: { basis: 'reason' | 'size'; '5': MoveLean; '21': MoveLean } | null
}
export interface MoversResponse {
  available: boolean; as_of: string; moves: Move[]
  summary: { side: 'up' | 'down'; reason: string; label: string; '5': MoveLean; '21': MoveLean }[]
}
export interface PracticeTotals {
  closed: number; open: number; waiting: number; no_fill: number; open_dollars: number
  dollars?: number; ret?: number; vs_spy?: number; win?: number; worst?: number
}
export interface PracticeTrade {
  as_of: string; ticker: string; name: string; rank: number; status: 'waiting' | 'open' | 'closed' | 'no_fill'; days: number
  entry_date: string | null; entry: number | null; exit_date: string | null; last: number | null
  ret: number | null; vs_spy: number | null; worst: number | null; can_short: boolean | null
}
export interface PracticeTrack {
  key: string; label: string; rule: string; past: { vs_spy: number; win: number; worst: number; worst_list: number; net?: number }
  lists: number; totals: PracticeTotals; shortable: { checked: number; yes: number; totals: PracticeTotals }; trades: PracticeTrade[]
}
export interface PracticeResponse {
  available: boolean; updated: string; stake: number; hold: number; lists_needed: number; tracks: PracticeTrack[]
}
export type ScreenRow = Record<string, number | string | null>
export interface BuiltInScreen { id: string; name: string; side: 'buy' | 'short'; rule: string; group: string; tested: string | null; columns: string[]; count: number; tickers: string[] }
export interface ScreensResponse {
  available: boolean; as_of: string; generated_at: string; stocks: number; with_facts: number; left_out: string[]; screens: BuiltInScreen[]; rows: Record<string, ScreenRow>
}
export interface PlanTrade {
  track: string; as_of: string; buy: string; short: string; buy_name: string; short_name: string; status: PracticeTrade['status']; days: number
  exit_date: string | null; legs: { entry: number; last: number; ret: number }[]; ret: number | null; vs_spy: number | null
}
export interface PlanTrack {
  key: string; label: string; rule: string; past: { since: number; ret: number; vs_spy: number | null; win: number; worst: number }
  totals: Omit<PracticeTotals, 'vs_spy'> & { vs_spy?: number | null }; trades: PlanTrade[]
}
export interface BuyIdea {
  ticker: string; name: string; market_cap: number | null; dollar_volume: number | null; close: number; stop: number | null; target: number | null
  why: string[]; report_date: string | null; chart: number[]
}
export interface PlansResponse { available: boolean; updated: string; as_of: string; today: { as_of: string; spy_vs_200: number; buys: BuyIdea[] } | null; stake: number; hold: number; tracks: PlanTrack[] }
export interface PlanCard extends Omit<BuyIdea, 'stop' | 'target'> {
  industry: string | null; source: string; stop_pct: number | null; target_pct: number | null; hold: number; exit_date: string
  headline: { date: string; title: string; link: string } | null
  now: { price: number; move: number; skip: string | null } | null
}
export interface PlanPick {
  as_of: string; side: 'buy' | 'short'; ticker: string; name: string; source: string; status: 'waiting' | 'open' | 'closed' | 'no_fill'
  days: number; entry: number | null; last: number | null; exit_date: string | null; how: 'stop' | 'target' | 'time' | null; ret: number | null; vs_spy: number | null
}
export interface PlanSide { closed: number; open: number; waiting: number; ret?: number; vs_spy?: number; win?: number }
export interface MorningPlan {
  available: boolean; as_of: string; trade_date: string; updated: string; prices_at: string | null
  buys: PlanCard[]; shorts: PlanCard[]; left_out: { ticker: string; side: 'buy' | 'short'; why: string }[]; trades: PlanPick[]; summary: { buy: PlanSide; short: PlanSide }
  macro: { score: number; label: string; stance: string; week_ago: number | null } | null
  industries: { strong: PlanMove[]; weak: PlanMove[] }; themes: PlanMove[]; news: NewsTrades | null; news_trades?: PlanPick[]; news_summary?: { buy: PlanSide; short: PlanSide }
  economy: { et_date: string; et_time: string; event: string; importance: string; estimate: number | null; previous: number | null; unit: string }[]
}
export type Win = '1M' | '2M' | '3M' | '6M' | '12M'
export interface SystemCheck { group: string; label: string; value: string; need: string; ok: boolean }
export interface SystemSignal { group: string; label: string; value: string; score: number | null; ok: boolean | null }
export interface SystemLead {
  ticker: string; name: string; industry: string | null; market_cap: number | null; side: 'buy' | 'short'; close: number; grades: Record<Win, number | null>; returns: Record<Win, number | null>
  stage: [string, string]; steady: number | null; report_date: string | null; exit_date: string | null; chart: number[]; against: string[]; strategy: 'dip' | 'book' | 'sector' | 'jump'; state: 'triggered' | 'waiting'
  trigger?: number; quarter?: string; filed?: string; checks?: SystemCheck[]; score?: number; signals?: SystemSignal[]
}
export interface SystemGroup { name: string; kind: 'industry' | 'theme'; n: number; score: number; wave: 'up' | 'down' | null; members?: string[]; windows: Record<Win, { up: number; down: number; ret: number | null; wave: 'up' | 'down' | null }> }
export interface SystemStock { t: string; n: string; i: string; c: number | null; g: (number | null)[]; r: (number | null)[]; s: [string, string]; co: string; p: boolean; d: number | null }
export interface SystemRule { name: string; side: string; persona: string; idea: string; rules: string[]; record: string; warning: string }
export interface SystemStrategy { n: number; name: string; family: string; persona: string; status: string; when: string; entry: string; exit: string; why: string; note: string }
/** One rule as really traded (docs/research/code/phase1_final.py). % and points a trade; low and high: 95% range; ex: against the average stock over the same days. */
export interface TradedResult {
  n: number; name: string; side: 'buy' | 'short'; grade: string; since: string | null; cut: string; trades: number; open: number; recent: number; gone: number; late_sale: number; dead: number
  gross: number; cost: number; net: number; net_low: number; net_high: number; win: number; worst: number; spy: number; ex: number; low: number; high: number; t: number; p: number; p_all: number; early: number | null; late: number | null
  half_cost: number; double_cost: number; walk: { years: number; right: number; ex: number | null; net: number | null }; need: number; need_all: number; power: number; with_close?: number | null; with_known?: number | null; with_lost0?: number | null; with_lost70?: number | null
}
export interface CoverageRow { n: number; period: string; needs: string[]; all: number; dead: number | null; use: 'yes' | 'with care' | 'no' }
export interface SystemResult { n: number; name: string; side: 'buy' | 'short'; trades: number; hold: number; avg: number; win: number; avg_win: number; avg_loss: number; worst_month: number | null; vs_spy: number; ex?: number; edge?: number; need?: number; early: number | null; late: number | null; t: number | null; grade: string; exam: number | null; exam_avg: number | null }
export interface Rulebook {
  status: Record<string, string>; rules: { dip: SystemRule; book: SystemRule; sector: SystemRule; jump: SystemRule }; families: string[]; when: Record<string, string>; results: { tested: string; label: string; rows: SystemResult[]; first_run: SystemResult[]; traded: TradedResult[]; coverage: CoverageRow[]; tried: number; labels: Record<string, string> }
  personas: { key: string; name: string; hold: string; edge: string; have: string; lack: string; count: number; live: string[]; next: string[] }[]
  strategies: SystemStrategy[]; signals: { group: string; name: string; tells: string; source: string; state: 'lead' | 'shown' | 'next' | 'missing' }[]
}
export interface SystemResponse {
  available: boolean; rulebook: Rulebook; as_of: string; trade_date: string; updated: string
  market: { spy: number; vs_200d: number; up: boolean; above: number; stocks: number; counts: Record<Win, { up: number; down: number }> }
  groups: SystemGroup[]; stocks: SystemStock[]; dips: SystemLead[]; book: SystemLead[]; book_note: string | null; passed_over: { ticker: string; name: string; side: string }[]
  book_live: { days: number; cumulative: number | null; spy_cumulative: number | null; first: string | null; last: string | null }; trades: PlanPick[]; summary: { dip: PlanSide; sector: PlanSide; jump: PlanSide }
  sector: SystemLead[]; jumps: SystemLead[]; jump_note: string | null; month_end: boolean; regime: { dimensions: { name: string; state: string; reading: string; tone: 'good' | 'bad' | 'plain' }[]; tags: string[] }
}
export interface StrategyNow { t: string; d: string; entry: string; new: boolean; stop: number | null; target: number | null; out: string; so_far: number | null }
export interface StrategyRule { n: number; side: 'buy' | 'short'; name: string; rule: string; hold: number; now: StrategyNow[] }
export interface StrategyStock { p: number | null; dollars: number | null; held: boolean; name: string; industry: string | null }
export interface StrategySignals {
  available: boolean; as_of: string; first: string; rules: StrategyRule[]; hypotheses: { n: number; side: 'buy' | 'short'; rule: string }[]; stocks: Record<string, StrategyStock>
  market: { n: number; name: string; side: 'for' | 'against'; on: boolean; record: { since: string; share: number; on: number; off: number; edge: number; t: number | null; grade: string } | null }[]
}
export interface StrategyTicker {
  available: boolean; as_of: string; first: string; ticker: string; known: boolean; stock: StrategyStock | null
  rows: { n: number; side: 'buy' | 'short'; name: string; hold: number; grade: string; now: StrategyNow | null; past: { trades: number; avg: number | null; win: number | null; ex: number | null; list: { d: string; entry: string | null; exit: string; state: string; r: number }[] } | null }[]
}
export type Band = 'short' | 'swing' | 'medium' | 'long' | 'structural'
export interface WaveBand { wave: -1 | 0 | 1; z: number | null; days: number; ret: number | null; extra: number | null }
export interface WaveStock {
  t: string; n: string; i: string | null; c: number | null; p: number; way: -1 | 0 | 1; stage: string | null; bands: Partial<Record<Band, WaveBand>>; main: Band | null; held: boolean
  odds: { low: number; mid: number; high: number; gain: number; up20: number; down10: number; n: number } | null
  start?: string; eff?: number; back?: number; driver?: string | null; parts?: { total: number; earnings: number; industry: number; group: string | null }; chart?: number[]
}
export interface WaveGroup { name: string; kind: 'industry' | 'theme'; n: number; members: string[]; bands: Record<Band, { up: number; down: number; up_before: number; down_before: number }> }
export interface WavesResponse {
  available: boolean; as_of: string; followed: number; stocks: WaveStock[]; funds: WaveStock[]; groups: WaveGroup[]
  record: { hold: number; stages: Record<string, { n: number; ret: number; ex: number }>; checked: { inside: number; from: string; on: string } }
}
export interface NewsTrade {
  kind: 'group' | 'stock'; title: string; label: string; middle: number; headline: { date: string; title: string; link: string }
  stocks: { ticker: string; name: string; prev_close: number; price: number; gap: number; stop_pct: number }[]
}
export interface NewsTrades {
  today: string; last_session: string; generated_at: string; failed_at?: string; market: number; buys: NewsTrade[]; shorts: NewsTrade[]
  buys_left: { group: string; why: string; middle: number }[]; shorts_left: { group: string; why: string; middle: number }[]
}
export interface PlanMove { name: string; move: number | null }
export interface FocusSummary {
  n: number; lists: number; lists_won?: number; ret?: number; vs_spy?: number; vs_spy_median?: number
  win?: number; beat?: number; worst?: number; first?: string; last?: string
}
export interface FocusResponse {
  available: boolean; as_of: string | null; hold: number; top: number; leads: FocusLead[]
  record: {
    live: FocusSummary; replayed: FocusSummary; open: number
    frozen_from: string; sessions_used: number; sessions: number
  }
  days: { as_of: string; n: number; vs_spy: number; ret: number; done: boolean }[]
}
export interface TrackRow {
  tier: Tier; direction: 'long' | 'short'; n: number
  '1d': number | null; '1d_beat': number | null; '1d_n': number
  '3d': number | null; '3d_beat': number | null; '3d_n': number
  '5d': number | null; '5d_beat': number | null; '5d_n': number
  '10d': number | null; '10d_beat': number | null; '10d_n': number
  hold: number | null; hold_n: number; closed: number; win_rate: number | null
}
export interface TrackTable { rows: TrackRow[]; scored: number; first?: string | null; last?: string | null }
export interface TrackResponse extends TrackTable { since: string | null; earlier?: TrackTable }

export type LabUniverse = 'all' | 'large'
export type BookVariant = 'industry_sector_neutral' | 'sector_neutral' | 'unconstrained'
export interface BookPosition { ticker: string; sector: string; weight: number; beta: number | null; score: number | null }
export interface BookRecord {
  days: number; cumulative: number | null; spy_cumulative: number | null
  pos_days: number | null; pos_months: number | null; months: number; sharpe: number | null
  first: string | null; last: string | null; review_in: number; status: string; not_counted?: number
}
export interface BookReplayRef {
  pos_days: number; pos_months: number; sharpe: number; ann_return: number
  worst_month: number; passed: boolean; days: number
}
export interface BookResponse {
  as_of: string | null; status: string; universe: LabUniverse; variant: BookVariant
  replay: string | null; signals: string[]; replay_test: BookReplayRef | null; review_after: number
  long: BookPosition[]; short: BookPosition[]; hedge: number | null
  live: BookRecord; daily: { date: string; total: number | null; cum: number | null; spy_cum: number | null }[]
}
export interface HealthFinding { severity: 'critical' | 'warn'; table: string; column: string; rule: string; detail: string }
export interface HealthResponse { status: 'ok' | 'warn' | 'critical' | 'unknown'; as_of?: string; findings: HealthFinding[] }
export interface JobRow {
  job: string; schedule: string; state: 'ok' | 'problem' | 'waiting' | 'unknown'; detail: string; last: string | null
}
export interface JobsResponse { checked_at: string; problems: number; jobs: JobRow[] }
export interface OptionsStatus {
  date?: string; status?: 'ok' | 'partial' | 'failed'; reason?: string; retrying?: boolean
  underlyings?: number; missing?: number; last: string | null; missed: string[]
}
export interface BriefingIdea {
  ticker: string; side: 'long' | 'short'; styles: string; conviction: number | null; tier: string | null
  entry: number | null; stop: number | null; target: number | null
  prev_close: number | null; price: number | null; gap: number | null; flag: string
}
export interface BriefingMove { ticker: string; group?: string; side?: string; prev_close: number | null; price: number | null; gap: number | null; flag: string }
export interface BriefingEarning { ticker: string; report_date: string; timing: string | null; estimate: number | null; actual: number | null; surprise: number | null }
export interface BriefingEvent { et_date: string; et_time: string; event: string; importance: string; estimate: number | null; previous: number | null; actual: number | null; unit: string }
export interface BriefingResponse {
  available: boolean; today?: string; generated_at?: string; last_session?: string
  schwab_login_days?: number | null
  status?: 'ok' | 'partial' | 'failed'; retrying?: boolean; refresh_failed_at?: string
  regime?: { date: string; label: string; composite: number } | null
  watchlist?: BriefingMove[]; ideas?: BriefingIdea[]; idea_flags?: number; priced?: number
  book?: { names: number; priced: number; long_gap: number | null; short_gap: number | null; movers: BriefingMove[] }
  earnings?: { today: BriefingEarning[]; week: BriefingEarning[] }
  economy?: { today: BriefingEvent[]; week: BriefingEvent[] }
}
export interface MacroCheck { name: string; sign: number | null; value: string }
export interface MacroLevel { value: number; date: string }
export interface MacroView {
  today: string; last_session: string; generated_at: string; failed_at?: string
  score: number; at_close: number; pre_market: boolean; label: 'risk-on' | 'mixed' | 'risk-off'; stance: string; cut: number
  week_ago: number; month_ago: number; history: { date: string; score: number }[]
  groups: { name: string; score: number; month_ago: number; checks: MacroCheck[] }[]
  missing: string[]; not_refreshed: string[]
  oil: { trend: string; vs_50: number; vs_200: number; month: number | null; quarter: number | null; curve: number | null
    supply: string | null; wti: MacroLevel | null; brent: MacroLevel | null; energy_quarter: number | null }
  world: { ticker: string; name: string; month: number | null; quarter: number | null; vs_200: number }[]
  early: { name: string; ticker: string; change: number }[]
  abroad: { name: string; price: number; change: number; at: string }[]
}
export type Moves = Record<string, number | null>
export interface BoardRow {
  id: string; name: string; unit: 'pct' | 'bp' | 'bps' | 'pts'; level: number; date: string; stale: boolean; now: number | null; worse_up: boolean
  moves: Moves; z: Moves; range: number | null
}
export interface Board {
  periods: string[]; missing: string[]; groups: { name: string; rows: BoardRow[] }[]
  unusual: { name: string; group: string; worse_up: boolean; unit: BoardRow['unit']; period: string; move: number; z: number }[]
}
export interface IndustryStock { ticker: string; name: string; market_cap: number | null; now: number | null; '1D': number | null; '5D': number | null; '1M': number | null; '3M': number | null; above_200: boolean | null }
export interface GroupRow extends BoardRow { members: number; breadth: number | null }
export interface IndustryRow extends GroupRow { sector: string | null; rank: number | null; side: 'strong' | 'weak' | null; best: IndustryStock[]; worst: IndustryStock[] }
export interface Industries {
  tide: number; tilt: boolean; sectors: (GroupRow & { fund: string })[]; industries: IndustryRow[]; rising: number; counted: number; unusual: Board['unusual']
  news: Record<string, { title: string; link: string; at: string; source: string }[]>; news_ok: boolean
}
export interface CompanyCds {
  name: string; ticker: string | null; spread: number; month: number | null; month_pct: number | null; quarter: number | null; quarter_pct: number | null
  quotes: number; last: string; stock_month: number | null; worse: boolean; better: boolean; quiet_stock: boolean
}
export interface FxPair {
  moves: Moves; z: Moves; range: number | null
  pair: string; code: string; group: 'Major' | 'Emerging' | 'Cross'; price: number; date: string; reading: string | null
  day: number | null; week: number | null; month: number | null; quarter: number | null; vs_200: number | null
}
export interface FxSummary { dollar_up: number; dollar_down: number; of: number; best: string; best_move: number; worst: string; worst_move: number }
export interface CountryEvent { at: string; event: string; high: boolean; actual: number | null; estimate: number | null; previous: number | null; unit: string }
export interface Country {
  code: string; name: string; pair: string | null
  stocks: { fund: string; day: number | null; week: number | null; month: number | null; quarter: number | null; vs_200: number } | null
  news: { title: string; link: string; at: string; source: string }[]
  calendar: { released: CountryEvent[]; next: CountryEvent[] } | null
}
interface SectionInfo { today: string; last_session: string; generated_at: string; failed_at?: string }
export interface MarketStory { title: string; link: string; at: string; topic: string; sources: string[] }
export interface EarlyMover {
  ticker: string; name: string; sector: string | null; gap: number; price: number; prev_close: number; dollars: number
  giant: boolean; label: string; headline: { date: string; title: string; link: string } | null
}
export type IndexId = 'SPY' | 'QQQ' | 'IWM'
export interface CorrelationRow {
  name: string; sector: string | null; corr: Record<IndexId, number>; beta: Record<IndexId, number>
  past: number | null; change: number | null; ret: number | null; own: number | null
}
export interface EtfRow {
  ticker: string; name: string; sector: string; corr: Record<IndexId, Record<string, number | null>>; moves: Record<string, number | null>
  beta: number | null; own: number | null; change: number | null; state: 'away' | 'closer' | 'steady' | null
  industries: { name: string; fit: number | null; weak: boolean }[]; near: { ticker: string; corr: number | null }[]
  line: Record<IndexId, (number | null)[]>; dates: string[] | null
}
export interface StretchedPair {
  buy: string; short: string; buy_name: string; short_name: string; z: number; corr: number; buy_month: number; short_month: number; line: (number | null)[]
}
export interface Correlation {
  date: string; indexes: Record<IndexId, string>; sectors: CorrelationRow[]; industries: CorrelationRow[]; broke_away: string[]; joined: string[]
  together: { now: number; percentile: number | null; median: number; history: { date: string; value: number }[] }
  etfs?: EtfRow[]; periods?: string[]; minutes_day?: string | null; minutes_missing?: string[]; pairs?: StretchedPair[]
  implied?: { now: number; date: string; percentile: number; median: number; since: string } | null
}
export type TodayPage = 'macro' | 'industries' | 'trending' | 'movers' | 'running' | 'morning'
export interface TodayMoves { on: boolean; why?: string; date?: string; is_today?: boolean; read_at?: string; values: Record<string, { move: number; at: number; price?: number }> }
export interface TrendingStock {
  ticker: string; name: string; sector: string | null; industry: string | null; industry_rank: number | null; market_cap: number | null; price: number
  side: 1 | -1; over: string[]; moves: Record<'now' | '1D' | '5D' | '1M' | '6M', number | null>; volume_x: number | null; trend: 'up' | 'down' | 'mixed' | null
  cds: { spread: number; month: number | null; worse: boolean } | null; news_ok: boolean; grade: 'solid' | 'explained' | 'industry' | 'other' | 'none'
  label: string; eps: 'beat' | 'missed' | null; headline: { date: string; title: string; link: string } | null; check_price: boolean; tested_short: boolean
}
export interface Trending {
  rows: TrendingStock[]; groups: { industry: string; side: 1 | -1; count: number; tickers: string[] }[]; scanned: number
  evidence: { side: 'buy' | 'short'; label: string; n: number; vs_average: number; vs_spy: number; win: number; t: number; periods: number; passed: boolean }[]
}
export interface MorningResponse {
  available: boolean; today?: string; last_session?: string; failed?: string[]
  macro?: MacroView | null
  board?: (SectionInfo & Board) | null
  industries?: (SectionInfo & Industries) | null
  trending?: (SectionInfo & Trending) | null
  correlation?: (SectionInfo & Correlation) | null
  company_cds?: (SectionInfo & { rows: CompanyCds[]; as_of: string | null; contradictory: number }) | null
  fx?: (SectionInfo & { pairs: FxPair[]; summary: { month?: FxSummary; quarter?: FxSummary } }) | null
  countries?: (SectionInfo & { countries: Country[] }) | null
  news?: { today: string; generated_at: string; failed_at?: string; stories: MarketStory[] } | null
  movers?: { today: string; generated_at: string; failed_at?: string; up: EarlyMover[]; down: EarlyMover[]; scanned: number } | null
}
export interface LabSignalRef { name: string; family: string; t: number }
export interface LabBucketInfo {
  id: number; name: string; label: string; style: string
  lead_count: number; live_signals: LabSignalRef[]; note: string
}
export interface LabSignalPct { signal: string; family: string; percentile: number }
export interface LabLead extends Omit<BucketLead, 'direction'> {
  direction: 'long' | 'short'
  side: 'long' | 'short'
  source: string
  lab_version: string
  hold_bars: number | null
  signals: LabSignalPct[]
  disagree: string[]
}
export interface LabLeadsResponse {
  as_of: string | null; side: 'long' | 'short'; universe: LabUniverse; total: number
  leads: LabLead[]; buckets: LabBucketInfo[]; lab_version: string | null
  results_changed: boolean
}

export interface IntradayStatus {
  running: boolean
  source: string | null
  watchlist: string[]
  prices: Record<string, { price: number; vwap: number | null; day_volume: number }>
  leads: number
  market_state: 'open' | 'before_open' | 'closed'
  can_connect: boolean
  next_open: string
  late_start: boolean
  open_anchored_signals_armed: boolean
  stalled: boolean
  saved_watchlist: WatchlistItem[]
  watchlist_cap: number
  restored_ticks: number
}

export interface WatchlistItem { ticker: string; group: string }

export interface WatchlistResponse {
  watchlist: string[]; saved_watchlist: WatchlistItem[]; watchlist_cap: number
}

export interface MoverRow {
  ticker: string; name?: string | null; sector?: string | null; weight?: number
  price: number; ret: number; contrib?: number; rvol?: number | null
  volume?: number | null; adv20?: number | null; price_source?: string; quote_ts?: number
}

export interface MoverSector { sector: string; weight: number; contrib: number; ret: number | null; n: number }

export interface PollStatus {
  day?: string; rounds?: number; calls_spent?: number; last_round_at?: string
  last_round_calls?: number; next_round_at?: string; pace?: string; stopped?: string
  usage?: { used: number; limit: number }; tickers?: number
}

/** Tick-rule signed volume per live ticker since the open (/api/intraday/netbuy). */
export interface NetBuy {
  buy: number
  sell: number
  net: number
  ratio: number | null
  points: [number, number][]      // [minute since 09:30 ET, cumulative net shares]
}

export interface Movers {
  day: string; as_of: number | null; polled_at: number | null
  index_move: number; index_move_scaled: number | null; covered_weight: number
  n_fresh: number; n_holdings: number; n_stale: number
  advancers: number; decliners: number
  top_up: MoverRow[]; top_down: MoverRow[]; unusual_volume: MoverRow[]
  sectors: MoverSector[]; curve_source: 'measured' | 'linear'
  poll: PollStatus; watchlist: Record<string, MoverRow>
}

export interface IntradayLead {
  ticker: string
  ts: number
  signal: string
  direction: string
  price: number
  detail: string
  snapshot_json: string
}


// ---- Reports -------------------------------------------------------------
export interface CohortLead {
  ticker: string; bucket: number; setup: string; sector: string
  market_cap: number | null; strength: number | null; rr: number | null
  entry: number | null; stop: number | null; target: number | null; risk_atr: number | null
  adx: number | null; rs_spy: number | null; mom_63: number | null; atr_pct: number | null
  pct_52w: number | null; trend_template: number | null; obv_slope: number | null
  up_down_vol: number | null; mfi: number | null; profit_margin: number | null
  roe: number | null; beta: number | null
}
export interface CohortBand { band: string; count: number; leads: CohortLead[] }
export interface CohortPeer {
  setup: string; count: number; cap_min: number | null; cap_max: number | null
  cap_median: number | null; median_rr: number; at_atr_cap: number; leads: CohortLead[]
}
export interface CohortRef extends Partial<CohortLead> {
  ticker: string; in_universe: boolean; is_lead?: boolean; cap_band?: string | null
}
export interface CohortReport {
  report: string; title: string; as_of: string; regime: string | null
  total_leads: number; cohort_size: number
  distribution: { band: string; by_bucket: Record<string, number>; total: number }[]
  bands: CohortBand[]; peers: CohortPeer[]; reference: CohortRef[]; notes: string[]
}
export interface ReportInfo {
  name: string; title: string; path: string; ask_for_it: string
  what: string; options: Record<string, string>
}

// ---- market map (/market) ------------------------------------------------
export interface MarketSector { sector: string; etf: string | null; contrib: number; etf_ret: number | null }
export interface MarketMover {
  ticker: string; name: string; sector: string; weight: number; ret: number; contrib: number
}
export interface MarketEtf { ticker: string; label: string; ret: number | null }
export interface MarketDay {
  date: string
  dates: string[]
  spy_ret: number | null
  est_ret: number | null
  residual: number | null
  coverage: number | null
  sectors: MarketSector[]
  leaders: MarketMover[]
  laggards: MarketMover[]
  groups: { name: string; etfs: MarketEtf[] }[]
  etf_count: number
}
export interface MarketLive { on: boolean; why?: string; phase: 'before' | 'open' | 'after' | 'closed'; read_at?: string; traded?: number; members?: number }
export interface MarketWindow extends MarketDay { live?: MarketLive; start: string; days: number; periods: string[]; best: MarketMover[]; worst: MarketMover[]; median_ret: number | null; weights_since: string | null; fund: string; index: string; funds: { fund: string; index: string }[]; top_share: number; up: number; down: number }
export interface DriverRow { ticker: string; name: string; sector: string; weight: number; up: number; down: number; days: number; ret: number; points: number; today: number | null }
export interface MarketDrivers {
  fund: string; index: string; period: string | null; periods: string[]; start: string; end: string; oldest: string; newest: string; days: number; ret: number; up_days: number; down_days: number; residual: number
  live: { on: boolean; why?: string; date?: string; read_at?: string; fund?: number | null }; rows: DriverRow[]
}
export interface MarketTrend {
  months: number
  start: string | null
  end: string | null
  sectors: string[]
  sector_etfs: Record<string, string>
  series: ({ date: string; spy: number } & Record<string, number | string>)[]
  monthly: { month: string; spy_ret: number; sectors: Record<string, number>; other: number; days: number }[]
  totals: Record<string, number>
  spy_total: number | null
}
export interface EtfSummary { ret: number; vs_spy: number | null; month: number | null; up: number; down: number; fall: number; from_high: number; line: number[] }
export type EtfCompare = '6M' | 'YTD' | '1Y' | '3Y' | '5Y' | '10Y'
export interface MarketEtf { ticker: string; label: string; group: string; rets: (number | null)[]; compare: Record<EtfCompare, number | null>; summary: EtfSummary | null }
export interface MarketEtfs { period: string | null; days: number; daily: boolean; dates: string[]; start: string; end: string; oldest: string; newest: string; rows: MarketEtf[] }

// ---- idea book (/ideas) ------------------------------------------------------
export interface IdeaBucket { name: string; sort_order: number; active: boolean }
export interface Idea {
  id: number
  ticker: string
  direction: 'long' | 'short'
  bucket: string
  entry_date: string
  entered_date: string | null
  entry_basis: 'open' | 'close'
  note: string
  source: string
  entry_px: number | null
  [k: string]: unknown          // ret_{k}d, spy_{k}d, excess_{k}d
}
export interface IdeaScoreRow {
  bucket: string; checkpoint: number; n: number
  win_rate: number | null; avg_ret: number | null; median_ret: number | null; avg_excess: number | null
}
export interface IdeaScorecard {
  checkpoints: number[]; buckets: string[]; first_only: boolean; ideas: number; rows: IdeaScoreRow[]
}

export interface Sure { mean: number; low: number; high: number; p: number }
export type WaveCategory = 'micro' | 'short' | 'medium' | 'long'
export type SetupKind = 'before' | 'breakout' | 'trend' | 'failed' | 'ending' | 'resume'
export type ScoreName = 'potential' | 'direction' | 'readiness' | 'alignment' | 'risk'
export interface NamedBy { n: number; side: 'buy' | 'short'; name: string; grade: string; new: boolean }
export interface IntelPlan { trigger: 'break' | 'open'; entry: number; valid: number; stop: number; risk: number; cost: number; hold: number; targets: { times: number; price: number }[]; usual_move: number; main: 'stop' | 'time'; needed: number | null; borrow?: number; borrow_hard?: number; available?: string
  past?: { win: number; gain: number; loss: number; net: number; trades: number; ratio: number | null } }
export interface Opportunity { ticker: string; name: string | null; industry: string | null; category: WaveCategory; kind: SetupKind; side: 'buy' | 'short'; grade: string; potential: number; direction: number; readiness: number; alignment: number; risk: number; rank: number
  place: number; of: number; signs: string[]; agree: NamedBy[]; differ: NamedBy[]; close: number; dollars: number; persona: string; plan: IntelPlan; answers?: LeadAnswers | null; alike?: LeadAlike | null; simple?: Record<string, number>; conditions?: LeadCondition[]; money?: { label: string; lead?: 'ahead' | 'behind' | 'inconclusive' | 'few'; net: number | null; low: number | null; high: number | null; n: number } | null; stage?: { name: string; sessions: number; travelled: number }; for: string[]; against: string[]; catalysts: { kind: string; at: string | null; seen?: string; text: string; link?: string; source?: string }[] }
export interface Forming { ticker: string; name: string | null; industry: string | null; category: WaveCategory; side: 'buy' | 'short'; tenth: number; chance: number; usual: number; days: number; level: number; close: number; signs: string[]; report?: string | null }
export interface GroupState { name: string; state: string; ahead_21: number; ahead_63: number; above: number; was: number; n: number }
interface SetupPeriod { trades: number; net: number; win: number; gain: number; loss: number; ex: Sure | null }
export interface SetupRecord { category: WaveCategory; kind: SetupKind; side: 1 | -1; hold: number; grade: string; exits: Record<'time' | 'stop' | 'two' | 'three', { learn: SetupPeriod; check: SetupPeriod; all: SetupPeriod } | null> }
export interface IgnitionRecord { tenths: number[]; tenths_check: number[]; base: number; base_check: number; order: Sure; order_calm: Sure; ex: { learn: Sure | null; check: Sure | null }; rows: number }
interface JournalSide { trades: number; net: number; ex: number; win: number; fall: number }
export interface IntelResponse { available: boolean; as_of: string; trade_date: string; updated: string; looked: number; rows: Opportunity[]; forming: Forming[]; sectors: GroupState[]; industries: GroupState[]; left: { why: string; n: number }[]
  market: { state: string; since: string; sessions: number; figures: Record<string, number>; month_ago: Record<string, number>; past: { state: string; days: number; mkt_21: Sure | null; mkt_63: Sure | null; ret_21: Sure | null; ret_63: Sure | null; usual: Record<string, number> } | null }
  strategies: { agree: { ticker: string; name: string | null; buy: string[]; short: string[] }[]; differ: { ticker: string; name: string | null; buy: string[]; short: string[] }[]; redundant: Overlap[]; conflicts: Overlap[] }
  journal: { rows: number; evenings: number; since: string | null; named: number; running: number; over: number; needed: number; groups: { side: string; shown: JournalSide | null; left: JournalSide | null }[]; order?: { by: string; trades: number; like: number | null; gap: number; net: number; won: number }[]
    status?: { status: string; shown: number; left: number }[]; frozen?: number; changed?: number; whole?: boolean; log?: { as_of: string; stocks: number; setups: number; shown: number; buys: number; shorts: number; market: string; recorded_at: string }[] }
  study: { setups: SetupRecord[]; ranking: Record<'buy' | 'short', Record<string, { learn: Sure | null; check: Sure | null }>>; ignition: Record<WaveCategory, { up: IgnitionRecord; dn: IgnitionRecord }>; groups: { kind: string; h: number; state: string; rows: number; learn: Sure | null; check: Sure | null }[] } }
type AnswerKey = 'potential' | 'direction' | 'magnitude' | 'duration' | 'wait' | 'risk'
export interface LeadAnswers { h: number; size_needed: number; with: number; against: number; base_with: number; base_against: number; size: number[]; when: number[]; better_price: number; better_usual: number; hurt: number[]; places: Record<AnswerKey, number>; beats: Record<AnswerKey, boolean> }
export interface LeadAlike { cases: number; holds: Record<string, { range: number[]; ahead: number; rose: number; up: number; down: number }>; closest: { t: string; d: string; r21: number; r63: number; r126: number }[] }
export interface LeadCondition { axis: string; value: string; label: string; n: number; net: number | null; low: number | null; high: number | null }
/** mean, low, high, chance of luck */
export type Est = [number, number, number, number] | null
export interface WaveLab { available: boolean; sizes: Record<string, number>; own: number; features: Record<string, string>
  answers: { h: number; question: string; words: string; rival: string; learn: Est; check: Est; simple: Est; gain: Est; beats: boolean; why: string[] }[]
  lists: { h: number; side: string; period: string; net: Est; ex: Est; rows: number }[]
  detect: { h: number; side: number; stage: string; period: string; waves: number; found: number; after: number | null; left: number | null; worst: number | null; signals: number; right: number; wrong_way: number; any_day: number }[]
  stages: WaveStage[]; catalysts: (WaveStage & { catalyst: string })[]
  others: Record<string, { rows: Record<string, number>; facts: ({ feature: string; rise_holds: boolean; fall_holds: boolean; sets_apart: boolean } & Record<string, number | string | boolean>)[] }>
  alike: { library: number; asked: number; horizons: Record<string, { order: Sure; up: Sure; down: Sure; held: { said: number; was: number; below: number; above: number }; fifths: number[] }> }
  replay: { evening: string; setups: number; study: number; both: number; same_net: number; compared: number; extra: number; largest: number | null }[] }
export interface WaveStage { category: WaveCategory; wave: number; stage: string; h: number; rows: number; with?: number; against?: number; with_any?: number; against_any?: number; learn_net: Est; learn_ex: Est; check_net: Est; check_ex: Est }
export interface MatrixCell { rule: string; axis: string; value: string; n: number; label: string; lead: string; risk: string; confidence: string; found: boolean; held: boolean; net: number | null; low: number | null; high: number | null; ex: number | null; learn_net: number | null; learn_ex: number | null; check_net: number | null; check_ex: number | null }
export interface ConditionLab { available: boolean; names: Record<string, string>; axes: Record<string, { title: string; values: string[] }>; labels: Record<string, string>; cells: MatrixCell[]
  summary: { found: number; held: number; ahead_again: number; cells: number; judged: number; by_luck: number[]; labels: Record<string, number>; whole: { n: number; labels: Record<string, number>; lead: Record<string, number> } }
  hypotheses: { n: number; what: string; why: string; learn: Est; check: Est; learn_net: Est; check_net: Est; supported: boolean; chance_learn: number; chance_check: number }[]
  rankers: Record<string, Record<string, Record<'learn' | 'check', { gap: Est; net: Est; ex: Est; won: number }>>>
  pairs: { a: string; b: string; share: number; both: number; alike: number | null; kind: string }[] }
export type Half = 'early' | 'late'
type Halves<T> = Record<Half, T>
export interface PickMeasure { net: Est; ex: Est; right: number | null; won: number | null; before: Est; double: Est; hard?: Est }
export interface FactorScore { h: number; score: string; single: boolean; skill: Halves<Est>; years: Record<string, number>; steady: number | null; turnover?: number; word?: Record<'buy' | 'short', string>; picks?: Record<'buy' | 'short', Halves<PickMeasure>> }
export interface EarlyList { picks: number; right: number | null; wrong_way: number | null; recall: number; any: number; way: number | null; target_first?: number; net?: Est; ex?: Est }
export interface WaveSide { steps: Record<string, Halves<{ a_day: number; right: number; wrong_way: number; recall: number }>>; best_rival: Halves<string>; lists: Record<string, Record<string, Halves<EarlyList>>>; against: Record<string, Halves<Est>>
  came: Record<string, Record<string, Partial<Halves<{ waves: number; never_listed: number; after: number; left: number; worst: number }>>>> }
export interface FactorLab { available: boolean; families: Record<string, { name: string; factors: string[]; main: number }>; names: Record<string, string>; hypotheses: { n: number; what: string; early: Est; late: Est; q: number; holds: boolean }[]; scores: FactorScore[]; gain: Record<string, Halves<Est>>
  wait: Record<string, Record<string, Record<string, { skill: Halves<Est>; net: Record<'buy' | 'short', Halves<Est>> }>>>; groups: Record<string, Record<string, { group: string; value: string; skill: Halves<number[] | null>; buy: { n: number; early: number | null; late: number | null }; short: { n: number; early: number | null; late: number | null } }[]>>
  answers: Record<string, Record<string, { skill: Halves<Est>; rival: Halves<Est> | null; calibration: Halves<{ tenths: [number, number][]; slope: number | null; said: number; was: number; skill?: number }> }>>; alike: { names: string[]; corr: number[][] }; adds: Record<string, Record<string, Halves<Est>>>; without: Record<string, Record<string, Halves<Est>>>
  waves: Record<string, { lists: number[]; buy: WaveSide; short: WaveSide }>; accounts: { first: string; last: string; equity: number; names: number; curves: Record<string, Record<string, number>>; runs: { score: string; side: 'both' | 'buys'; run: string; early: AccountMeasure; late: AccountMeasure; all: AccountMeasure }[] } }
export interface PredictedRow { ticker: string; name: string | null; industry: string | null; close: number; dollars: number; families: Record<string, number>; rose: number; move: number; worst: number; ahead: number; cost: number; cost_hard: number; available: string | null; up?: number; dn?: number; ready?: boolean }
export interface CohortRecord { score: string; h: number; side: 'buy' | 'short'; persona: string; evenings: number; over: number; picks: number; waiting: number; done: number; not_filled: number; unresolved: number; net?: number; net_hard?: number; ex?: number; right?: number; won?: number }
export interface Predictions { available: boolean; as_of: string; trade_date: string; stocks: number; lists: { h: number; score: string; side: 'buy' | 'short'; supported: boolean; rows: PredictedRow[] }[]; steps: Record<'buy' | 'short', Record<string, number | { fit: number; ready: number }>>; abstains: boolean; words: Record<string, string>; personas: Record<string, string>
  record: CohortRecord[]; needed: number; evenings: number; since: string | null; whole: boolean; accounts: { start?: string; as_of?: string; begin?: number; spy?: number; rows?: Record<string, { equity: number; fall: number; traded: number; gross: number; fees: number; waiting: number }> } }
export interface AccountMeasure { sessions: number; a_year?: number; swing?: number; sharpe?: number; worst_fall?: number; low?: number | null; high?: number | null; turnover?: number; fees?: number; borrowed?: number; spy_a_year?: number; average_a_year?: number; beta?: number; largest?: number; sector?: number; names?: number; gross?: number }
export interface BookLab { available: boolean; chosen: string; equity: number; first: string; last: string; shown: string[]; curves: Record<string, Record<string, number>>; runs: { version: string; side: 'both' | 'buys'; run: string; learn: AccountMeasure; check: AccountMeasure; all: AccountMeasure }[]
  anatomy: Record<string, { years: Record<string, number>; legs: Record<'learn' | 'check', Record<string, number>>; best: Record<'learn' | 'check', { 'without the best 10 names': number }> }> & { borrow: { version: string; thin_borrow: number; learn: AccountMeasure; check: AccountMeasure }[] }
  live: { version: string; start: string; as_of: string; evenings: number; equity: number; begin: number; fees: number; borrowed: number; curve: { d: string; net: number; gross: number; buys: number; spy: number; average: number }[]; held: { ticker: string; side: string; shares: number; value: number }[] } | null }
export interface Overlap { a: [number, string]; b: [number, string]; share: number; both: number; a_name?: string | null; b_name?: string | null }
export interface LabSpec { category: WaveCategory; kinds: SetupKind[]; side: 'buy' | 'short' | 'both'; exit: 'time' | 'stop' | 'two' | 'three'; weights: Record<ScoreName, number>; least: number; most_risk: number; markets: string[]; agree: number; clean: boolean; top: number }
export interface LabMeasure { trades: number; net?: number; win?: number; gain?: number; loss?: number; ex?: Sure | null; luck?: number | null; fall?: number; sorting?: Sure | null; years?: { y: string; ex: number; net: number; n: number }[] }
export interface LabResult { spec: LabSpec; runs: number; hold: number; learn: LabMeasure; check?: LabMeasure }
interface LabBrief { trades: number; net: number | null; ex: number | null }
export interface LabOptions { available: boolean; kinds: Record<SetupKind, string>; holds: Record<WaveCategory, number>; markets: string[]; default: LabSpec; runs: { at: string; spec: LabSpec; checked: boolean; learn: LabBrief; check: LabBrief | null }[] }

// ---- Phase 6: the opportunity board and its engines ----
export interface Two<T> { early: T; late: T }
export interface Money { n: number; net: number | null; low: number | null; high: number | null }
export interface CaseStats { won: number; right: number; factor: number | null; target: number; stop: number; time: number; best: number; worst: number; low_10: number; high_90: number; days: number }
export interface BoardEvidence { plan: Two<Money>; held: Two<Money>; ex: Two<Money>; more: Two<CaseStats | null>; proven: boolean }
export interface BoardPlan { entry: number; zone: [number, number]; stop: number; target: number; risk: number; gain: number; cost: number; ratio: number | null; needed: number | null; hold: number; borrow?: number; borrow_hard?: number; available?: string }
// ---- Phase 9: the accounts as a whole ----
export interface DeskRisk { positions: number; waiting?: number; equity: number; gross: number; net: number; bought?: number; sold_short?: number; cash?: number; beta?: number; volatility?: number; bets?: number; alike?: number | null; worst_day?: number; worst_fall?: number; sectors?: [string, number][]; industries?: [string, number][]; largest?: number; drives?: { ticker: string; share: number }[]; days_to_sell?: number; slow?: number; reports?: number | null; stale?: number; unresolved?: number; leans?: Record<string, number>; on_both_sides?: string[]
  stress?: { what: string; result: number }[]; replay?: { what: string; result: number; spy: number; known: number }[]; from: { market: number; sector: number; stock: number; trades: number; costs: number; borrowing: number; all: number; sessions: number } | null }
export interface DeskPage { accounts: Record<string, DeskRisk>; limits: Record<string, number>; as_of: string | null; questions: Record<string, string> }
export interface ShadowAccount { words: string; since: string; evenings: number; missed: string[]; unfilled: number; rebuilt: { since: string; equity: number; result: number } | null; corrected: number; equity: number; result: number; spy: number; fall: number; bought: number; sold_short: number; next_bought: number; next_sold: number; names: number; size: number; fees: number; borrowed: number }
export interface Fit { suits: boolean; why: string[]; volatility: number; adds: number; alike: number; sector: number; beta: number; size: number; account: string; held: boolean; book: { what: string; note: string; shares: number; on: string; place?: number } | null }
export interface StudyAccount { a_year: number; swing: number; sharpe: number; sortino: number; fall: number; calmar: number; beta: number; tracking: number; information: number | null; ahead: number; spy: number; same_exposure: number; exposure: number; gross: number; turnover: number; costs: number; borrowed: number; months_up: number; longest_under: number; alpha: Est; alpha_all: Est; names: number; shorts: number }
type ListShift = { right: [number, number]; usual: [number, number]; recall: [number, number]; net: [number, number]; ex: [number, number]; outcomes: Record<string, number> & { before: Record<string, number> } }
export interface PortfolioStudy { available: boolean; made: string; verdicts: Record<string, { words: string; chance: number; held: boolean } & Two<Est>>; accounts: Record<string, Two<StudyAccount>>; spy: Two<{ a_year: number; swing: number; sharpe: number; fall: number }>; random: Two<Record<string, { mean: number; low: number; high: number; below: number }>>; hedges: Record<string, Two<StudyAccount> & { matched: Two<number> }>; partners: number; capacity: Record<string, Two<{ a_year: number; sharpe: number; fall: number; costs: number; exposure: number }>>
  explain: Record<string, Two<{ parts: Record<string, number>; all: number; factors?: Record<string, number> }>>; falls: Record<string, Record<string, number>>; fixed: Record<string, Two<ListShift>>; manifest: { code: string; python: string; packages: Record<string, string> } }
export interface LeadRow { portfolio?: { answers: Record<string, { ok: boolean | null; text: string }>; fit: Fit | null }; ticker: string; name: string | null; side: 'buy' | 'short'; kind: string; h: number; class: string; place: number; close: number; industry: string | null; sector: string | null; group: string | null; near: boolean; persona: string; also: string[]
  wave: { type: string; state: string; sessions: number; travelled: number | null }; engines: Record<string, { place: number; cover: number; run: number; gain: number }>; large: number; cover: number; for: string[]; against: string[]; why_not: string[]; plan: BoardPlan; dollars: number; swing: number
  catalysts: { kind: string; at: string; text: string; link?: string }[]; report: string | null; strategies: string[]; alike: { cases: number; h: string; range: [number, number, number]; ahead: number; rose: number } | null; forward: PaperRow | null
  id: string | null; first: string | null; rebuilt: boolean; until: string; strategy: string; open: boolean; ready: string; change: string; why_changed: string | null; order: { order: string; limit: number; shares: number; until: string; stop_at: number | null; target_at: number | null; words: PlanWords; original: boolean; signal?: number }; next_order: { limit: number; shares: number; until: string; stop_at: number | null; target_at: number | null }; sizes: Record<string, number>; range: TradeRange | null
  paper: { status: string; signal: number | null; session?: string | null; fill: number | null; ret: number | null; days: number } | null
  view: string; rank: number; of: number; why_rank: string; conditions: { n: number; words: string; met: boolean; usable: boolean; with: Two<number | null> | null; without: Two<number | null> | null }[]; like_now: { what: string; state: string; early: PastCell; late: PastCell; poor: boolean }[]
  regime: { group: string; form: string; turns: string[]; ahead: number; ahead_21: number; own: number; faster: boolean; quiet: number; buying: number; half: number; month: number; quarter: number } | null }
export type PastCell = [number, number | null, number | null]
export interface MarketNow { state: string; words: string; sessions: number; forming: boolean; confirmed: string; sure: number | null; votes: { what: string; yes: boolean }[]; swing: number | null; broad_50: number | null; broad_200: number | null }
export interface GroupNow { name: string; state: string; ahead_21: number | null; ahead_63: number | null; above: number | null; was: number | null; stocks: number; apart: boolean; since: number }
export interface LedgerAccount { side: string; words: string; start: string; begin: number; sessions: number; equity: number; cash: number; realized: number; unrealized: number; fees: number; borrowed: number; corrected: number; unresolved: number; stale: number; held: number; orders: number; passed: number; fall: number; spy: number; sold: number; corrections: number }
export interface BoardResponse { missing: string[]; views: Record<string, string>; regime: { market: MarketNow; industries: GroupNow[]; sectors: GroupNow[] } | null; checks: Record<string, { what: string; needed: string; have: string; ok: boolean }[]>; conditions_found: { tested: number; usable: number }
  turning: { turn: string; name: string; confirmed_by: string; count: number; stocks: { ticker: string; name: string | null; group: string; half: number; month: number; ahead: number }[]; past: Two<{ cases: number; confirmed: number; lead: number; matched: Est }> | null }[]
  available: boolean; as_of: string; trade_date: string; updated: string; stocks: number; market: { state: string; since: string; sessions: number }; rows: LeadRow[]; counts: Record<string, Record<string, Record<string, number>>>; kinds: Record<string, { name: string; why: string }>; classes: Record<string, string>
  engines: Record<string, { name: string; idea: string; h: number; fails: string }>; way: string; evidence: Record<string, StrategyEvidence>; monitor: BoardMonitor; unique: Record<'buy' | 'short', { stocks: number; records: number }> & { stocks: number; records: number }; readiness: Record<string, string>; size_words: Record<string, [string, string]>; begin: number; use: Record<string, PlanWords>; evidence_of: string
  paper: { rows: PaperRow[]; plans: { plan: PlanWords; main: boolean; older?: boolean; side: string; seen: number; opened: number; open: number; closed: number; expired: number; no_result: number }[]; money: Record<string, LedgerAccount>; whole: boolean; faults?: string[]; portfolio?: DeskPage; followed?: Record<string, ShadowAccount>; evenings: number }; caught: { h: number; side: string; moves: number; named: number; wrong: number; seen: number; page: number | null }[]
  reasons: { kind: string; reason: string; n: number; ret: number }[]; reason_words: Record<string, string>; needed: number; evenings: number; since: string | null; whole: boolean }
// ---- Phase 7: trade management ----
export interface PlanWords { entry: string; entry_rule: string; stop: string; stop_rule: string; exit: string; exit_rule: string }
export interface TradeMade { n: number; trades?: number; filled?: number; by_opp?: number | null; net?: number | null; won?: number; gain?: number | null; loss?: number | null; factor?: number | null; ex?: number | null; ex_spy?: number | null; stopped?: number; target?: number; tail?: number; worst?: number; days?: number; net_sure?: Est; opp_sure?: Est; ex_sure?: Est }
export interface StrategyEvidence extends Two<TradeMade & { opportunities: number }> { strategy: string; plan: string; held: Two<{ n: number; net: number | null; sure: Est; ex: number | null }>; chance: number; proven: boolean }
export interface PaperRow { older?: boolean; strategy: string; kind: string; side: string; h: number; plan: string; seen: number; evenings: number; over: number; opened: number; open: number; closed: number; expired: number; no_result: number; net?: number | null; low?: number | null; high?: number | null }
export interface TradeRange { cases: number; of: string; for: number[]; against: number[]; end: number[]; price: { for: number[]; end: number[] }; goals: { units: number; stop: string; price: number; share: number; days: number | null; forecast: boolean }[] }
type Told = { id: string; ticker: string; name: string | null; side: string; kind: string; h: number; first: string }
type BySide = Partial<Record<'buy' | 'short', Record<string, number>>>
export interface BoardMonitor { changes: BySide; states: BySide; alive: Record<'buy' | 'short', number>; turned: (Told & { change: string; state: string; why: string })[]; turned_all: number; expired: (Told & { what: string; note: string; net: number | null })[]; expired_all: number }
export interface TradeAccount { a_year: number; swing: number; sharpe: number | null; sortino: number | null; fall: number; tail: number; same_exposure: number; exposure: number; fees: number; taken: number }
interface MomentumAccount { a_year: number; spy: number; fall: number; spy_fall: number; names: number; sharpe: number; alpha: Est; alpha_all: Est }
type WaitCount = { missed_gains: number; missed_gain: number | null; avoided_losses: number; avoided_loss: number | null; price: number | null }
type ExitCount = { early?: number; gain_kept?: number; gain_cut_short?: number; loss_avoided?: number; left_too_soon?: number; after?: number }
export interface TradeLab { available: boolean; made: string; plans: Record<string, PlanWords & { id: string }>; use: Record<string, string>; opportunities: Record<string, number>; kinds: Record<string, string>; evidence: Record<string, StrategyEvidence>; hypotheses: { n: number; text: string; parts: Record<string, Two<Est>>; unit: string; chance: number; holds: boolean }[]
  compared: Record<string, Record<string, { made: Two<TradeMade>; better: Record<string, Two<Est> & { chance?: number; better?: boolean }> | null }>>; waiting: Record<string, Record<string, Two<WaitCount>>>; ways_out: Record<string, Record<string, Two<ExitCount>>>; year_by_year: Record<string, { chosen: Record<string, string>; net: Est; usual: Est; gain: Est }>
  accounts: Record<string, Record<string, Two<TradeAccount | null>>>; sizes: Record<string, Record<string, Two<TradeAccount | null>>>; size_words: Record<string, [string, string]>
  breakouts: Record<number, { sides: Record<string, { n: number; plans: Record<string, { made: Two<TradeMade> }>; taken: Record<string, { real: number; false: number }> }> }>; waves: Record<number, { type: string; sides: Record<string, Record<string, { n: Two<number>; plans: Record<string, Two<TradeMade>>; left: Two<number | null>; never_developed: Two<number> }>> }>
  catalysts: { n: number; guidance: string; sides: Record<string, Record<number, Record<string, Two<{ n: number; ex: Est; net: Est }>>>> }; momentum: { accounts: Record<string, Two<MomentumAccount>> }; ranges: Record<string, { forecast: Record<string, { n: number; skill: number; miss: number; tenths: [number, number][]; usable: boolean }> }>
  readiness: Record<string, { state: Record<string, { plan: Two<Est> & { n: Two<number> }; held: Two<Est> }>; change: Record<string, Two<Est> & { n: Two<number> }> }>
  effects: { reports: { left_out_before: number; share: number; before: [number, number][]; after: [number, number][]; turned: string[] }; halts: { unresolved: number; doubt: number; sold_late: number }; once: { stock_days: number; opportunities: number }; net: { limits: boolean; before: (number | null)[]; after: (number | null)[] }[] } }
// ---- Phase 8: regimes and suitability ----
type RegimeAccount = { a_year: number; fall: number; sharpe: number; exposure: number; same_exposure: number }
type LearnedList = { n: number; right: number; usual: number; recall: number; net: number; ex: number; against: number; left: number }
type Outcome3 = [number | null, number | null, number]
export interface RegimeLab { available: boolean; made: string; verdicts: Record<string, { n: number; words: string; held: boolean; usable: boolean; corrected: number; parts: ({ h: number | null; made: Two<number | null>; made_rest?: Two<number | null>; share?: Two<number | null> } & Two<Est>)[] }>
  cells: Record<string, Record<string, Two<PastCell>>>; all: Record<string, Two<PastCell>>; accounts: Record<string, Record<string, Two<RegimeAccount | null>>>; market: { state: { episodes: number; states: Record<string, { sessions: number; episodes: number; length: number } & Record<'5' | '21' | '63', Two<Outcome3>>> } }
  turns: Record<string, { name: string; was: string } & Two<{ cases: number; confirmed: number; lead: number; net: number; net_waiting: number; matched: Est }>>; waves: Record<string, { wave: string; questions: Record<string, { usual: Two<number>; skill: Two<Est>; leans_on: string[] }>; lists: Record<string, Two<LearnedList>>; missed: Two<{ waves: number; seen_before: number; seen_later: number; never: number; delay: number }> }>
  momentum: Record<string, Two<RegimeAccount>>; controls: { planted: Record<string, [boolean, boolean]>; nothing: Record<string, { tries: number; held: number }> } }
export interface TradeCube { fields: string[]; plans: string[]; groups: Record<string, string[]>; cells: Record<string, (number | null)[]> }
export type Made = { n: number; net: Est; ex: Est; right: number } | null
export interface EngineLab { available: boolean; way: string; ways: Record<string, string>; engines: Record<string, { name: string; idea: string; h: number; facts: string[]; fails: string }>; kinds: Record<string, { name: string; why: string }>; claims: ({ n: number; text: string; chance: number; holds: boolean } & Two<Est>)[]
  skill: Record<number, Record<string, Two<Est>>>; gain: Record<number, Record<string, Two<Est>>>; move: Record<number, Record<string, Two<Est>>>; picks: Record<number, Record<string, Record<string, Two<{ net: Est; ex: Est; right: number }>>>>; votes: Record<number, Record<string, Record<string, Two<Made>>>>; pairs: Record<number, Record<string, Record<string, Two<Made>>>>
  evidence: Record<string, BoardEvidence>; waves: Record<number, { type: string; sides: Record<string, { states: Record<string, Two<{ n: number; large_with: number; large_against: number; best: number; worst: number; plan_target: number; ex: Est }>>; lists: Record<string, Record<string, Two<{ right: number; wrong_way: number; target_first: number; stopped: number; plan: Est }>>> }> }>
  backlog: { name: string; asks: string; have: string; missing: string }[] }

export const api = {
  sectors: () => get<string[]>('/sectors'),
  criteria: () => get<Criteria>('/criteria'),
  backtestAvailable: () => get<{ available: boolean; max_tickers: number }>('/backtest/available'),
  intradayStart: (source: 'replay' | 'live', watchlist?: string[]) =>
    post<IntradayStatus>('/intraday/start', { source, watchlist }),
  intradayStop: () => post<IntradayStatus>('/intraday/stop', {}),
  intradayStatus: () => get<IntradayStatus>('/intraday/status'),
  intradaySetWatchlist: (add: string[] = [], remove: string[] = [], group?: string) =>
    post<WatchlistResponse>('/intraday/watchlist', { add, remove, group }),
  intradayWatchlist: () => get<WatchlistResponse>('/intraday/watchlist'),
  liveMovers: (top = 10) => get<Movers>(`/live/movers?top=${top}`),
  intradayNetBuy: (points = 78) => get<Record<string, NetBuy>>(`/intraday/netbuy?points=${points}`),
  glossary: () => get<GlossaryResponse>('/glossary'),
  research: (ticker: string) => get<ResearchReport>(`/research/${ticker}`),
  reference: () => get<ReferenceResponse>('/reference'),
  decisions: () => get<DecisionsResponse>('/decisions'),
  bucketLeads: (p: { bucket?: number; min_rr?: number; top_n?: number } = {}) => {
    const q = new URLSearchParams()
    if (p.bucket != null) q.set('bucket', String(p.bucket))
    if (p.min_rr != null) q.set('min_rr', String(p.min_rr))
    if (p.top_n != null) q.set('top_n', String(p.top_n))
    return get<BucketLeadsResponse>(`/leads/buckets?${q}`)
  },
  labLeads: (p: { bucket?: number; side: 'long' | 'short'; top_n?: number; universe?: LabUniverse }) =>
    get<LabLeadsResponse>(`/leads/lab${qs(p)}`),
  playbook: (p: { side: 'long' | 'short'; bucket?: number; universe?: LabUniverse; top_n?: number }) =>
    get<PlaybookResponse>(`/playbook${qs(p)}`),
  playbookBuckets: (side: 'long' | 'short', universe: LabUniverse = 'all') =>
    get<{ buckets: PlaybookBucket[] }>(`/playbook/buckets${qs({ side, universe })}`),
  playbookTrack: () => get<TrackResponse>('/playbook/track'),
  focus: () => get<FocusResponse>('/focus'),
  plan: () => get<MorningPlan>('/plan'),
  system: () => get<SystemResponse>('/system'),
  journal: () => get<JournalResponse>('/journal'),
  intel: () => get<IntelResponse>('/intel'),
  labWaves: () => get<WaveLab>('/lab/waves'),
  labConditions: () => get<ConditionLab>('/lab/conditions'),
  labBook: () => get<BookLab>('/lab/book'),
  labFactors: () => get<FactorLab>('/lab/factors'),
  predictions: () => get<Predictions>('/predictions'),
  board: () => get<BoardResponse>('/board'),
  labEngines: () => get<EngineLab>('/lab/engines'),
  labPortfolio: () => get<PortfolioStudy>('/lab/portfolio'),
  labRegimes: () => get<RegimeLab>('/lab/regimes'),
  labTrades: () => get<TradeLab>('/lab/trades'),
  labTradeGroups: (h: number, side: string) => get<TradeCube>(`/lab/trades/groups?h=${h}&side=${side}`),
  labOptions: () => get<LabOptions>('/lab/opportunities'),
  labRun: (spec: LabSpec, check: boolean) => post<LabResult>('/lab/opportunities', { spec, check }),
  bigMoves: (year?: number) => get<BigMovesResponse>(`/big-moves${year ? `?year=${year}` : ''}`),
  stockDay: (t: string, day: string) => get<StockDay>(`/stock-day?ticker=${encodeURIComponent(t)}&day=${encodeURIComponent(day)}`),
  waves: () => get<WavesResponse>('/waves'),
  strategySignals: () => get<StrategySignals>('/strategy-signals'),
  strategyTicker: (t: string) => get<StrategyTicker>(`/strategy-signals?ticker=${encodeURIComponent(t)}`),
  practice: () => get<PracticeResponse>('/practice'),
  screens: () => get<ScreensResponse>('/screens'),
  themes: () => get<ThemesResponse>('/themes'),
  portfolio: () => get<PortfolioResponse>('/portfolio'),
  practicePlans: () => get<PlansResponse>('/practice/plans'),
  practiceBorrow: (as_of: string, ticker: string, can_short: boolean | null) => post<{ saved: boolean }>('/practice/borrow', { as_of, ticker, can_short }),
  movers: () => get<MoversResponse>('/movers'),
  library: () => get<LibraryResponse>('/library'),
  running: () => get<RunningResponse>('/watchlist/running'),
  todayMoves: (page: TodayPage) => get<TodayMoves>('/today-moves' + qs({ page })),
  morning: () => get<MorningResponse>('/morning'),
  briefing: () => get<BriefingResponse>('/briefing'),
  jobs: () => get<JobsResponse>('/jobs'),
  optionsStatus: () => get<OptionsStatus>('/options/status'),
  health: () => get<HealthResponse>('/data-health'),
  book: (universe: LabUniverse = 'all', variant: BookVariant = 'industry_sector_neutral') =>
    get<BookResponse>(`/book${qs({ universe, variant })}`),
  labBuckets: (side: 'long' | 'short', universe: LabUniverse = 'all') =>
    get<{ buckets: LabBucketInfo[] }>(`/lab/buckets${qs({ side, universe })}`),
  intradayLeads: () => get<IntradayLead[]>('/intraday/leads'),
  intradayPurge: () => post<{ purged: boolean; removed_buffer: boolean }>('/intraday/purge', {}),
  leads: (f: LeadFilters = {}) => get<LeadsResponse>('/leads' + leadsQuery(f)),
  reports: () => get<{ reports: ReportInfo[] }>('/reports'),
  cohort: (p: { setup?: string; bucket?: number; reference?: string; setups_only?: boolean } = {}) =>
    get<CohortReport>('/reports/cohort' + qs(p)),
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
  indicators: (ticker: string) => get<IndicatorReport>(`/indicators/${encodeURIComponent(ticker)}`),
  indicatorCatalog: () => get<IndicatorCatalogEntry[]>('/indicators/catalog'),
  indicatorScreen: (flags: string, min_bullish = 0) =>
    get<ScreenResult[]>('/indicators/screen' + qs({ flags, min_bullish })),
  marketDay: (date?: string) => get<MarketDay>('/market/day' + (date ? qs({ date }) : '')),
  marketLive: (fund: string) => get<MarketWindow>('/market/live' + qs({ fund })),
  marketWindow: (p: { fund: string; period?: string; start?: string; end?: string }) => get<MarketWindow>('/market/window' + qs(p)),
  marketDrivers: (p: { fund: string; period?: string; start?: string; end?: string }) => get<MarketDrivers>('/market/drivers' + qs(p)),
  marketTrend: (months: number, fund: string) => get<MarketTrend>('/market/trend' + qs({ months, fund })),
  marketEtfs: (p: { period?: string; start?: string; end?: string }) => get<MarketEtfs>('/market/etfs' + qs(p)),
  ideaBuckets: () => get<IdeaBucket[]>('/ideas/buckets'),
  addIdeaBucket: (name: string) => post<IdeaBucket>('/ideas/buckets', { name }),
  ideas: (p: { bucket?: string; direction?: string } = {}) => get<Idea[]>('/ideas' + qs(p)),
  addIdea: (b: { ticker: string; direction: string; bucket: string; note?: string }) => post<Idea>('/ideas', b),
  deleteIdea: (id: number) => del<{ deleted: number }>(`/ideas/${id}`),
  ideaScorecard: (p: { first_only?: boolean; direction?: string } = {}) =>
    get<IdeaScorecard>('/ideas/scorecard' + qs(p)),
}

export type Ahead = Record<'1' | '2' | '3', number | null>
export interface ThemeLeader { theme: string; ret: number; stand_in: boolean; next: Ahead; spy_next: Ahead; unfinished: number[]; fall: number | null; stocks: { ticker: string; ret: number }[] }
export interface ThemeYear { year: number; spy: number; count: number; top: ThemeLeader[]; bottom: { theme: string; ret: number }[] }
export interface ThemeNow { theme: string; fund: string; group: string; ytd: number | null; m1: number | null; m3: number | null; m6: number | null; y1: number | null; money: number | null; above200: boolean | null; signal: 'in' | 'out' | null; stocks: string[] }
export interface ThemeTest { reading: string; name: string; end: 'top' | 'bottom'; vs_average: number; vs_spy: number; win: number; t: number; halves: number[]; passed: boolean }
export interface StockSign { sign: string; name: string; n: number; a_time?: number; double?: number; base_double?: number; halve?: number; base_halve?: number; median?: number; base_median?: number; mean?: number; base_mean?: number; wins?: number; useful: boolean }
export interface ThemesResponse {
  available: boolean; as_of: string; years: ThemeYear[]; now: ThemeNow[]; tests?: ThemeTest[]
  summary: { years: number; n: number; median: number; spy: number; beat: number; lost: number }[]
  grid: { theme: string; group: string; fund: string; opened: string; years: Record<string, [number, boolean]> }[]
  launches?: { months: number; funds: number; vs_spy: number; median: number; behind: number }[]
  stocks?: { from: string; to: string; stocks: number; signs: StockSign[] } | null
}

export type RkKind = 'index' | 'momentum' | 'worst'
type Pair = { ret: number | null; fund: number | null }
export interface RkMember { ticker: string; name: string; sector: string; weight: number; since: number; new: boolean }
export interface RkVersion {
  annual: number; fund_annual: number; years_ahead: number; years_counted: number; fall: number; fund_fall: number; years: (Pair & { year: number })[]
  ytd: Pair; month: Pair; live: Pair; t: number; passed: boolean; curve: Record<string, number>; members: RkMember[]; left: string[]
}
export interface RkIndex { id: string; band: string; stocks: number; fund: string; low: number; high: number | null; flattered: boolean; versions: Record<RkKind, RkVersion> }
export interface PortfolioResponse { available: boolean; as_of: string; decided: string; live_from: string; versions: Record<RkKind, string>; indexes: RkIndex[]; funds: Record<string, Record<string, number>> }
