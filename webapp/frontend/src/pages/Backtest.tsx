import { useEffect, useState } from 'react'
import {
  LineChart, Line, AreaChart, Area, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer,
} from 'recharts'
import { api, type BacktestResult } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, pct, num } from '../lib/format'
import { Card, PageHeader, Button, Stat, Spinner, ErrorBanner, Empty, Badge } from '../components/ui'

export default function Backtest() {
  const strategies = useAsync(() => api.strategies(), [])
  const dates = useAsync(() => api.dates(), [])
  const avail = useAsync(() => api.backtestAvailable(), [])
  const gated = avail.data ? !avail.data.available : false

  const [strategy, setStrategy] = useState('ma_crossover')
  const [params, setParams] = useState<Record<string, number>>({})
  const [topN, setTopN] = useState(3)
  const [commission, setCommission] = useState(5)
  const [range, setRange] = useState<{ start: string; end: string }>({ start: '', end: '' })

  const [result, setResult] = useState<BacktestResult | null>(null)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const current = strategies.data?.find((s) => s.name === strategy)

  useEffect(() => {
    if (current) setParams({ ...current.params })
  }, [current])

  useEffect(() => {
    if (dates.data?.length && !range.start) {
      setRange({ start: dates.data[0], end: dates.data[dates.data.length - 1] })
    }
  }, [dates.data, range.start])

  async function run() {
    setRunning(true); setError(null)
    try {
      const res = await api.backtest({
        strategy, params, top_n: topN, start: range.start, end: range.end,
        account_value: 100000, commission_bps: commission,
      })
      setResult(res)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setRunning(false)
    }
  }

  const chartData = result?.equity_curve.map((p, i) => ({
    date: p.date,
    strategy: Math.round(p.equity),
    benchmark: Math.round(result.benchmark_curve[i]?.equity ?? p.equity),
  })) ?? []
  const ddData = result?.drawdown_curve.map((p) => ({ date: p.date, dd: -p.drawdown })) ?? []

  return (
    <div>
      <PageHeader title="Backtest" subtitle="Run a strategy over history and grade it vs SPY" />

      {gated && (
        <div className="mb-5 rounded-xl border border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-900">
          <span className="font-semibold">Backtesting is paused on the full dataset.</span> The
          backtester isn't vectorized yet and would take hours across {avail.data?.max_tickers
            ? `${(8000).toLocaleString()}+` : 'thousands of'} tickers. It's a planned
          performance pass (ROADMAP “edge track”). Screening &amp; daily leads are unaffected.
        </div>
      )}

      <Card className="mb-6 p-5">
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
          <Labeled label="Strategy">
            <select value={strategy} onChange={(e) => setStrategy(e.target.value)} className={inputCls}>
              {strategies.data?.map((s) => <option key={s.name} value={s.name}>{s.label}</option>)}
            </select>
          </Labeled>
          {current && Object.keys(current.params).map((k) => (
            <Labeled key={k} label={k.replace(/_/g, ' ')}>
              <input
                type="number" step="any" value={params[k] ?? ''}
                onChange={(e) => setParams((p) => ({ ...p, [k]: Number(e.target.value) }))}
                className={inputCls}
              />
            </Labeled>
          ))}
          <Labeled label="top N">
            <input type="number" min={1} max={10} value={topN}
              onChange={(e) => setTopN(Number(e.target.value))} className={inputCls} />
          </Labeled>
          <Labeled label="commission bps">
            <input type="number" step="any" min={0} value={commission}
              onChange={(e) => setCommission(Number(e.target.value))} className={inputCls} />
          </Labeled>
          <Labeled label="start">
            <select value={range.start} onChange={(e) => setRange((r) => ({ ...r, start: e.target.value }))} className={inputCls}>
              {dates.data?.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </Labeled>
          <Labeled label="end">
            <select value={range.end} onChange={(e) => setRange((r) => ({ ...r, end: e.target.value }))} className={inputCls}>
              {dates.data?.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </Labeled>
        </div>
        <div className="mt-4">
          <Button onClick={run} disabled={running || !range.start || gated}>
            {running ? 'Running…' : gated ? 'Unavailable on full dataset' : 'Run backtest'}
          </Button>
        </div>
      </Card>

      {running && <Spinner label="Simulating day by day…" />}
      {error && <ErrorBanner message={error} />}
      {!running && !result && !error && <Empty message="Configure a strategy and run a backtest." />}

      {result && !running && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Stat label="Net return" value={pct(result.scorecard.net_return)}
              tone={result.scorecard.net_return >= 0 ? 'good' : 'bad'}
              sub={`benchmark ${pct(result.scorecard.benchmark_return)}`} />
            <Stat label="Sharpe" value={num(result.scorecard.sharpe, 2)} />
            <Stat label="Max drawdown" value={pct(result.scorecard.max_drawdown)} tone="bad" />
            <Stat label="Trades" value={result.costs.num_trades}
              sub={`costs ${usd(result.costs.total_costs)}`} />
          </div>

          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-gray-700">Equity curve vs benchmark</h3>
              <Badge tone={result.scorecard.verdict.startsWith('BEATS') ? 'green' : 'amber'}>
                {result.scorecard.verdict}
              </Badge>
            </div>
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={chartData} margin={{ left: 8, right: 8, top: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#9ca3af' }} minTickGap={48}
                  axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: '#9ca3af' }} width={64}
                  tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`} axisLine={false} tickLine={false} />
                <Tooltip formatter={(value) => usd(Number(value))} />
                <Legend />
                <Line type="monotone" dataKey="strategy" stroke="#4f46e5" strokeWidth={2} dot={false} name="Strategy" />
                <Line type="monotone" dataKey="benchmark" stroke="#9ca3af" strokeWidth={1.5}
                  strokeDasharray="4 4" dot={false} name="SPY" />
              </LineChart>
            </ResponsiveContainer>
          </Card>

          <Card className="p-5">
            <h3 className="mb-3 text-sm font-semibold text-gray-700">Drawdown</h3>
            <ResponsiveContainer width="100%" height={160}>
              <AreaChart data={ddData} margin={{ left: 8, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#9ca3af' }} minTickGap={48}
                  axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: '#9ca3af' }} width={48}
                  tickFormatter={(v) => pct(v, 0)} axisLine={false} tickLine={false} />
                <Tooltip formatter={(value) => pct(Math.abs(Number(value)))} />
                <Area type="monotone" dataKey="dd" stroke="#dc2626" fill="#fee2e2" strokeWidth={1.5} />
              </AreaChart>
            </ResponsiveContainer>
          </Card>
        </div>
      )}
    </div>
  )
}

const inputCls = 'w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100'

function Labeled({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-medium text-gray-500">{label}</span>
      {children}
    </label>
  )
}
