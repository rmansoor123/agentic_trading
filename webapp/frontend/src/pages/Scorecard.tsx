import { useEffect, useState } from 'react'
import { api, type ScorecardData } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { pct, num, usd } from '../lib/format'
import { Card, PageHeader, Button, Stat, Spinner, ErrorBanner, Empty, Badge } from '../components/ui'

export default function Scorecard() {
  const strategies = useAsync(() => api.strategies(), [])
  const dates = useAsync(() => api.dates(), [])
  const avail = useAsync(() => api.backtestAvailable(), [])
  const gated = avail.data ? !avail.data.available : false
  const [strategy, setStrategy] = useState('ma_crossover')
  const [range, setRange] = useState({ start: '', end: '' })
  const [data, setData] = useState<ScorecardData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (dates.data?.length && !range.start) {
      setRange({ start: dates.data[0], end: dates.data[dates.data.length - 1] })
    }
  }, [dates.data, range.start])

  async function run() {
    setLoading(true); setError(null)
    try {
      setData(await api.scorecard({ strategy, top_n: 3, start: range.start, end: range.end }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  const beats = data?.verdict.startsWith('BEATS')

  return (
    <div>
      <PageHeader title="Scorecard" subtitle="Honest performance metrics and the verdict vs SPY">
        <select value={strategy} onChange={(e) => setStrategy(e.target.value)} className={inputCls}>
          {strategies.data?.map((s) => <option key={s.name} value={s.name}>{s.label}</option>)}
        </select>
        <Button onClick={run} disabled={loading || !range.start || gated}>
          {loading ? 'Computing…' : gated ? 'Unavailable on full dataset' : 'Compute'}
        </Button>
      </PageHeader>

      {gated && (
        <div className="mb-5 rounded-xl border border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-900">
          <span className="font-semibold">Scorecard is paused on the full dataset.</span> It runs
          the backtester, which isn't vectorized yet and would take hours across thousands of
          tickers — a planned performance pass (ROADMAP “edge track”). Daily leads are unaffected.
        </div>
      )}

      {loading && <Spinner label="Grading the strategy…" />}
      {error && <ErrorBanner message={error} />}
      {!loading && !data && !error && <Empty message="Pick a strategy and compute its scorecard." />}

      {data && !loading && (
        <div className="space-y-6">
          <Card className={`p-5 ${beats ? 'border-l-4 border-emerald-500' : 'border-l-4 border-amber-500'}`}>
            <div className="flex items-center justify-between">
              <div>
                <div className="text-xs uppercase tracking-wide text-gray-400">Benchmark verdict</div>
                <div className="mt-1 text-lg font-semibold text-gray-900">{data.verdict}</div>
              </div>
              <Badge tone={beats ? 'green' : 'amber'}>
                {beats ? 'edge confirmed' : 'no edge'}
              </Badge>
            </div>
          </Card>

          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Stat label="Net return" value={pct(data.net_return)} tone={data.net_return >= 0 ? 'good' : 'bad'}
              sub={`SPY ${pct(data.benchmark_return)}`} />
            <Stat label="CAGR" value={pct(data.cagr)} />
            <Stat label="Sharpe" value={num(data.sharpe, 2)} sub={`Sortino ${num(data.sortino, 2)}`} />
            <Stat label="Max drawdown" value={pct(data.max_drawdown)} tone="bad" />
            <Stat label="Win rate" value={pct(data.win_rate)} sub={`profit factor ${num(data.profit_factor, 2)}`} />
            <Stat label="Avg win / loss" value={`${usd(data.avg_win)} / ${usd(data.avg_loss)}`} />
            <Stat label="Exposure" value={pct(data.exposure)} sub={`turnover ${num(data.turnover, 2)}`} />
            <Stat label="Trades" value={data.num_trades} />
          </div>
        </div>
      )}
    </div>
  )
}

const inputCls = 'rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100'
