import { useState } from 'react'
import { api } from '../lib/api'
import type {
  IndicatorReport, IndicatorRow, IndicatorFlag, IndicatorCatalogEntry, ScreenResult,
} from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { Card, PageHeader, Spinner, ErrorBanner, Badge, Button, Empty } from '../components/ui'

const CATEGORIES: { key: IndicatorRow['category']; label: string }[] = [
  { key: 'trend', label: 'Trend / Momentum' },
  { key: 'volatility', label: 'Volatility / Volume' },
  { key: 'fundamental', label: 'Fundamental' },
  { key: 'relative', label: 'Relative & Analyst' },
]

function flagTone(f: IndicatorFlag): 'green' | 'red' | 'gray' {
  return f === 'bullish' ? 'green' : f === 'bearish' ? 'red' : 'gray'
}

function fmtValue(v: number | null): string {
  if (v == null) return 'n/a'
  if (Math.abs(v) < 1 && v !== 0) return v.toFixed(3)
  return v.toLocaleString(undefined, { maximumFractionDigits: 2 })
}

function TallyChips({ t }: { t: IndicatorReport['tally'] }) {
  return (
    <div className="flex items-center gap-2">
      <Badge tone="green">{t.bullish} bullish</Badge>
      <Badge tone="red">{t.bearish} bearish</Badge>
      <Badge tone="gray">{t.neutral} neutral</Badge>
    </div>
  )
}

function Panel({ report }: { report: IndicatorReport }) {
  return (
    <Card className="p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">{report.ticker}</h2>
          <div className="tnum text-xs text-gray-400">as of {report.as_of}</div>
        </div>
        <TallyChips t={report.tally} />
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {CATEGORIES.map(({ key, label }) => {
          const rows = report.indicators.filter((i) => i.category === key)
          if (!rows.length) return null
          return (
            <div key={key}>
              <div className="mb-2 text-xs font-medium uppercase tracking-wide text-gray-400">{label}</div>
              <div className="divide-y divide-gray-50">
                {rows.map((r) => (
                  <div key={r.name} className="flex items-center justify-between py-1.5 text-sm">
                    <span className="text-gray-600">{r.name.replace(/_/g, ' ')}</span>
                    <div className="flex items-center gap-3">
                      <span className="tnum text-gray-800">{fmtValue(r.value)}</span>
                      <Badge tone={flagTone(r.flag)}>{r.flag}</Badge>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

interface Condition { name: string; flag: IndicatorFlag }

function ScreenSection({ catalog, onPick }: {
  catalog: IndicatorCatalogEntry[]; onPick: (ticker: string) => void
}) {
  const [conds, setConds] = useState<Condition[]>([])
  const [selName, setSelName] = useState('')
  const [selFlag, setSelFlag] = useState<IndicatorFlag>('bullish')
  const [minBullish, setMinBullish] = useState(0)
  const [results, setResults] = useState<ScreenResult[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const addCond = () => {
    if (!selName) return
    if (conds.some((c) => c.name === selName)) return
    setConds([...conds, { name: selName, flag: selFlag }])
    setSelName('')
  }

  const run = async () => {
    setLoading(true); setError(null)
    try {
      const flags = conds.map((c) => `${c.name}:${c.flag}`).join(',')
      setResults(await api.indicatorScreen(flags, minBullish))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <Card className="mt-6 p-6">
      <h3 className="mb-1 text-base font-semibold text-gray-900">Screen the universe by flags</h3>
      <p className="mb-4 text-sm text-gray-500">
        Add indicator conditions — results match <span className="font-medium">every</span> selected flag.
      </p>

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="mb-1 block text-xs font-medium text-gray-500">Indicator</span>
          <select
            data-testid="cond-name"
            value={selName}
            onChange={(e) => setSelName(e.target.value)}
            className="rounded-lg border border-gray-300 px-3 py-2 text-sm"
          >
            <option value="">Select…</option>
            {catalog.map((c) => (
              <option key={c.name} value={c.name}>{c.name.replace(/_/g, ' ')}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs font-medium text-gray-500">Flag</span>
          <select
            value={selFlag}
            onChange={(e) => setSelFlag(e.target.value as IndicatorFlag)}
            className="rounded-lg border border-gray-300 px-3 py-2 text-sm"
          >
            <option value="bullish">bullish</option>
            <option value="bearish">bearish</option>
            <option value="neutral">neutral</option>
          </select>
        </label>
        <Button variant="secondary" onClick={addCond}>Add condition</Button>
        <label className="text-sm">
          <span className="mb-1 block text-xs font-medium text-gray-500">Min bullish</span>
          <input
            type="number"
            min={0}
            value={minBullish}
            onChange={(e) => setMinBullish(Number(e.target.value))}
            className="tnum w-24 rounded-lg border border-gray-300 px-3 py-2 text-sm"
          />
        </label>
        <Button onClick={run}>Run screen</Button>
      </div>

      {conds.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {conds.map((c) => (
            <button
              key={c.name}
              onClick={() => setConds(conds.filter((x) => x.name !== c.name))}
              className="inline-flex items-center gap-1 rounded-md bg-gray-50 px-2 py-1 text-xs text-gray-600 hover:bg-gray-100"
              title="remove"
            >
              {c.name.replace(/_/g, ' ')} · {c.flag} <span className="text-gray-400">✕</span>
            </button>
          ))}
        </div>
      )}

      {loading && <Spinner />}
      {error && <div className="mt-4"><ErrorBanner message={error} /></div>}
      {results && !loading && (
        results.length === 0
          ? <Empty message="No tickers match these conditions." />
          : (
            <div className="mt-5 overflow-hidden rounded-lg border border-gray-100">
              <table className="w-full text-sm" data-testid="screen-results">
                <thead className="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-400">
                  <tr>
                    <th className="px-4 py-2">Ticker</th>
                    <th className="px-4 py-2">Bullish</th>
                    <th className="px-4 py-2">Bearish</th>
                    <th className="px-4 py-2">Neutral</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {results.map((r) => (
                    <tr
                      key={r.ticker}
                      onClick={() => onPick(r.ticker)}
                      className="cursor-pointer hover:bg-indigo-50/50"
                    >
                      <td className="px-4 py-2 font-medium text-indigo-700">{r.ticker}</td>
                      <td className="tnum px-4 py-2 text-emerald-600">{r.tally.bullish}</td>
                      <td className="tnum px-4 py-2 text-red-600">{r.tally.bearish}</td>
                      <td className="tnum px-4 py-2 text-gray-500">{r.tally.neutral}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
      )}
    </Card>
  )
}

export default function Analyze() {
  const catalog = useAsync(() => api.indicatorCatalog(), [])
  const [ticker, setTicker] = useState('')
  const [query, setQuery] = useState('')
  const report = useAsync<IndicatorReport | null>(
    () => (query ? api.indicators(query) : Promise.resolve(null)), [query])

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    setQuery(ticker.trim().toUpperCase())
  }

  const loadTicker = (t: string) => { setTicker(t); setQuery(t) }

  return (
    <div>
      <PageHeader
        title="Analyze"
        subtitle="Per-stock technical, fundamental & relative indicators — which flags are firing"
      />

      <form onSubmit={submit} className="mb-6 flex items-center gap-3">
        <input
          data-testid="ticker-input"
          value={ticker}
          onChange={(e) => setTicker(e.target.value)}
          placeholder="Ticker (e.g. AAPL)"
          className="w-56 rounded-lg border border-gray-300 px-4 py-2 text-sm uppercase focus:border-indigo-500 focus:outline-none"
        />
        <Button type="submit">Analyze</Button>
      </form>

      {report.loading && <Spinner />}
      {report.error && <ErrorBanner message={report.error} />}
      {!report.loading && !report.error && report.data && <Panel report={report.data} />}
      {!query && !report.loading && (
        <Empty message="Enter a ticker to see its indicator panel, or run a flag screen below." />
      )}

      {catalog.data && <ScreenSection catalog={catalog.data} onPick={loadTicker} />}
    </div>
  )
}
