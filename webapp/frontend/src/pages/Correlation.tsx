import { useState } from 'react'
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from '../components/ui'
import { api, type Correlation as Data, type CorrelationRow, type IndexId } from '../lib/api'
import { pct, tone } from '../lib/macro'
import { useAsync } from '../lib/useAsync'

const IDS: IndexId[] = ['SPY', 'QQQ', 'IWM']
const time = (iso: string) => new Date(iso).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const shade = (v: number) => (v >= 0.8 ? 'bg-indigo-200 text-indigo-950' : v >= 0.6 ? 'bg-indigo-100 text-indigo-900' : v >= 0.4 ? 'bg-indigo-50 text-indigo-900' : 'text-gray-700')
const signed = (v: number | null) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}`)

function History({ t }: { t: Data['together'] }) {
  const W = 640, H = 150, L = 30, B = 18
  const h = t.history
  const x = (i: number) => L + (i / (h.length - 1)) * (W - L - 6)
  const y = (v: number) => 6 + (1 - v) * (H - B - 6)
  const years = h.map((p, i) => ({ i, y: p.date.slice(0, 4) })).filter((p, k, a) => k > 0 && p.y !== a[k - 1].y)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Average correlation of industries with the S&P 500 over three years, now ${t.now.toFixed(2)}`}>
      {[0, 0.5, 1].map((v) => <g key={v}><line x1={L} x2={W - 6} y1={y(v)} y2={y(v)} className="stroke-gray-200" /><text x={L - 6} y={y(v) + 3} textAnchor="end" className="fill-gray-500 text-[10px]">{v}</text></g>)}
      {years.map((p) => <text key={p.y} x={x(p.i)} y={H - 4} textAnchor="middle" className="fill-gray-500 text-[10px]">{p.y}</text>)}
      <polyline points={h.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')} fill="none" strokeWidth={2} className="stroke-indigo-600" />
      <circle cx={x(h.length - 1)} cy={y(t.now)} r={3.5} className="fill-indigo-600" />
    </svg>
  )
}

function Table({ rows, sector }: { rows: CorrelationRow[]; sector: boolean }) {
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="tnum w-full min-w-[820px] text-[13px]">
        <thead>
          <tr className="text-xs text-gray-500"><th /><th colSpan={3} className="px-2 font-medium">Correlation</th><th colSpan={3} className="px-2 font-medium">Move for each 1% in the index</th><th colSpan={3} className="px-2 font-medium">Against the S&P 500</th></tr>
          <tr className="text-right text-xs text-gray-500"><th className="py-1 text-left font-medium">{sector ? 'Industry' : 'Sector'}</th>
            {['S&P', 'Nasdaq', 'Small'].map((n) => <th key={n} className="px-2 font-medium">{n}</th>)}{['S&P', 'Nasdaq', 'Small'].map((n) => <th key={n} className="px-2 font-medium">{n}</th>)}
            <th className="px-2 font-medium" title="Correlation over the last 63 sessions minus the year before">Change</th><th className="px-2 font-medium">3 months</th><th className="pl-2 font-medium" title="Three-month return left after taking out what the S&P 500's move explains">Its own part</th></tr>
        </thead>
        <tbody>{rows.map((r) => (
          <tr key={r.name} className="border-t border-gray-100 text-right">
            <td className="py-1.5 pr-3 text-left font-medium text-gray-800">{r.name}{sector && r.sector && <span className="ml-2 text-xs font-normal text-gray-400">{r.sector}</span>}</td>
            {IDS.map((k) => <td key={k} className={`px-2 ${shade(r.corr[k])}`}>{r.corr[k].toFixed(2)}</td>)}
            {IDS.map((k) => <td key={k} className="px-2 text-gray-700">{r.beta[k].toFixed(1)}%</td>)}
            <td className="px-2 text-gray-700">{signed(r.change)}</td><td className={`px-2 ${tone(r.ret)}`}>{pct(r.ret)}</td><td className={`pl-2 ${tone(r.own)}`}>{pct(r.own)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

const VIEWS = { follow: 'Follow the market most', apart: 'Go their own way', broke: 'Breaking away', joined: 'Moving closer', all: 'All' } as const
type View = keyof typeof VIEWS

export default function Correlation() {
  const { data, loading, error } = useAsync(() => api.morning(), [])
  const [view, setView] = useState<View>('follow')
  if (loading) return <Spinner label="Loading correlations…" />
  if (error) return <ErrorBanner message={error} />
  const d = data?.correlation
  const header = <PageHeader title="Index correlation" subtitle="How closely each industry moves with the S&P 500, the Nasdaq 100 and small caps." />
  if (!d) return <div>{header}<Card className="p-4"><p className="text-sm text-gray-500">This page has not been built yet. The next morning run retries it.</p></Card></div>
  const by = Object.fromEntries(d.industries.map((r) => [r.name, r]))
  const rows = { follow: d.industries.slice(0, 15), apart: d.industries.slice(-15).reverse(), broke: d.broke_away.map((n) => by[n]), joined: d.joined.map((n) => by[n]), all: d.industries }[view]
  const p = d.together.percentile
  const state = p == null ? null : p >= 0.8 ? 'unusually tight' : p <= 0.2 ? 'unusually loose' : 'normal'
  const top = d.industries[0], low = d.industries[d.industries.length - 1]
  return (
    <div className="space-y-4">
      {header}
      <Card className="p-5">
        <div className="grid gap-6 lg:grid-cols-2">
          <div>
            <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-semibold text-gray-900">How tightly industries move together</h2>
              {d.failed_at && <Badge tone="amber">refresh failed, showing {time(d.generated_at)} PT</Badge>}</div>
            <p className="mt-2 text-sm text-gray-800">The average industry has a correlation of <b className="tnum">{d.together.now.toFixed(2)}</b> with the S&P 500{state && <>, which is {state} for the past three years (middle value {d.together.median.toFixed(2)})</>}. At 1 everything moves with the market; near 0 each goes its own way.</p>
            <p className="mt-2 text-sm text-gray-800">Closest to the market: <b>{top.name}</b> ({top.corr.SPY.toFixed(2)}), moving about {top.beta.SPY.toFixed(1)}% for each 1% in the S&P. Furthest: <b>{low.name}</b> ({low.corr.SPY.toFixed(2)}).</p>
            <p className="mt-2 text-sm text-gray-800">Use it to see your real exposure: trades in several industries near the top of this list are close to one trade on the market.</p>
          </div>
          <History t={d.together} />
        </div>
        <details className="mt-3 border-t border-gray-100 pt-3 text-sm">
          <summary className="cursor-pointer font-medium text-gray-700">Does correlation say what comes next? We tested it on 2000 to 2026, and nothing passed</summary>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-gray-700">
            <li>Industries that broke away from the market, upward or downward, did not keep going reliably.</li>
            <li>Industries that lagged or ran ahead of the S&P 500 over a week did not catch up or give back in a way you could trade.</li>
            <li>No industry reliably moved before the S&P 500: of 83 tested, none was strong enough even in the first half of the history.</li>
            <li>Closest: the most correlated industries trailed the average by 0.2% over the next month (t 2.6, our bar is 3), but almost all of that came before 2013.</li>
            <li>After unusually tight periods the S&P 500 gained 1.7% over the next month against 0.8% normally. Those periods are few and clustered around selloffs, so this is not proof (t 1.1).</li>
          </ul>
        </details>
        <p className="mt-3 text-xs text-gray-400">Daily moves over the last 63 sessions, closing prices of {d.date}, built {time(d.generated_at)} PT. Every stock in an industry counts the same.</p>
      </Card>
      <Card className="p-4">
        <h3 className="text-base font-semibold text-gray-900">Sectors</h3>
        <Table rows={d.sectors} sector={false} />
      </Card>
      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-gray-900">Industries</h3>
          <div className="flex flex-wrap rounded-lg border border-gray-200 p-0.5 text-sm">
            {(Object.keys(VIEWS) as View[]).map((k) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)} className={`rounded-md px-3 py-1 ${view === k ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{VIEWS[k]}</button>)}
          </div>
        </div>
        <p className="mt-1 text-xs text-gray-500">Darker means closer to the index. "Its own part" is the three-month return left after taking out what the S&P 500 explains.{view === 'broke' && ' These follow the S&P 500 at least 0.10 less than over the year before.'}{view === 'joined' && ' These follow the S&P 500 at least 0.10 more than over the year before.'}</p>
        {rows.length ? <Table rows={rows} sector /> : <p className="mt-3 text-sm text-gray-500">None right now.</p>}
      </Card>
    </div>
  )
}
