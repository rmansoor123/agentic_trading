import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from '../components/ui'
import { plainReason, TodayMove, TodayNote, Why } from '../components/TodayBits'
import { api, type TodayMoves, type TrendingStock } from '../lib/api'
import { useToday } from '../lib/useToday'
import { pct, tone } from '../lib/macro'
import { useAsync } from '../lib/useAsync'

const time = (iso: string) => new Date(iso).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const utc = (s: string) => (/Z|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`)
const MOVES = [['now', 'pre-market'], ['1D', '1D'], ['5D', '5D'], ['1M', '1M']] as const
type View = 'reason' | 'industry' | 'unexplained' | 'all'
const IN: Record<View, TrendingStock['grade'][]> = { reason: ['solid', 'explained'], industry: ['industry'], unexplained: ['other', 'none'], all: ['solid', 'explained', 'industry', 'other', 'none'] }

// the same limits as barstore.trending.NEED: [most stocks, companies above $50 billion]
const NEED: Record<string, [number, number, string]> = { now: [3, 1.5, 'before the open'], '1D': [5, 2.5, 'in the last session'], '5D': [10, 5, 'in 5 days'] }
function rule(s: TrendingStock): string {
  const giant = (s.market_cap ?? 0) >= 50e9
  const size = (p: string) => { const v = Math.abs(s.moves[p as 'now'] ?? 0) * 100; return v.toFixed(v < 9.95 ? 1 : 0) }
  const parts = s.over.map((p) => `${size(p)}% ${NEED[p][2]} (needs ${NEED[p][giant ? 1 : 0]}%)`)
  return `${s.side > 0 ? 'rose' : 'fell'} ${parts.join(' and ')}`
}

function Stock({ s, today }: { s: TrendingStock; today: TodayMoves | null }) {
  const against = s.trend && s.trend !== 'mixed' && (s.trend === 'up') !== (s.side > 0)
  return (
    <li className="border-t border-gray-100 py-3 first:border-t-0">
      <div className="flex items-baseline gap-2 text-sm">
        <Link to={`/research?ticker=${s.ticker}`} className="font-semibold text-indigo-700 hover:underline">{s.ticker}</Link>
        <span className="min-w-0 flex-1 truncate text-gray-600">{s.name}</span><span className="tnum text-gray-800">${s.price.toFixed(2)}</span>
      </div>
      <div className="tnum mt-1 flex flex-wrap gap-x-4 text-xs text-gray-500">
        <TodayMove t={today} id={s.ticker} />
        {MOVES.filter(([k]) => s.moves[k] != null).map(([k, label]) => <span key={k}>{label} <span className={`${s.over.includes(k) ? 'font-semibold' : ''} ${tone(s.moves[k])}`}>{pct(s.moves[k])}</span></span>)}
        {s.volume_x != null && s.volume_x >= 1.5 && <span className="text-gray-800">volume {s.volume_x.toFixed(1)}x normal</span>}
      </div>
      <Why label="Why it's here">{rule(s)}</Why>
      <Why label="Reason">
        <span className={s.grade === 'solid' ? 'font-semibold' : 'text-gray-500'}>{plainReason(s.label)}{s.eps ? ` (${s.eps} estimates)` : ''}</span>
        {s.headline && <>{s.grade === 'other' ? '. Latest story: ' : ': '}{s.headline.link.startsWith('http') ? <a href={s.headline.link} target="_blank" rel="noreferrer" className="hover:text-indigo-700 hover:underline">{s.headline.title}</a> : s.headline.title} <span className="whitespace-nowrap text-xs text-gray-400">{time(utc(s.headline.date))}</span></>}
      </Why>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-gray-500">
        {s.tested_short && <Badge tone="red">jumped without a story</Badge>}
        {s.check_price && <Badge tone="amber">check the price: extreme move, no story</Badge>}
        {s.trend && <span>{s.trend === 'mixed' ? 'no clear trend' : against ? `against its ${s.trend}trend` : `in ${s.trend === 'up' ? 'an up' : 'a down'}trend`}</span>}
        {s.industry && <span>{s.industry}{s.industry_rank != null && `, industry rank ${Math.round(s.industry_rank * 100)} of 100`}</span>}
        {s.cds && <span className={s.cds.worse ? 'font-medium text-red-700' : ''}>CDS {s.cds.spread.toFixed(0)}{s.cds.month != null && ` (${s.cds.month > 0 ? '+' : ''}${s.cds.month.toFixed(0)} in a month)`}{s.cds.worse && ', worsening'}</span>}
      </div>
    </li>
  )
}

function Side({ title, rows, today }: { title: string; rows: TrendingStock[]; today: TodayMoves | null }) {
  return (
    <Card className="min-w-0 p-4">
      <h3 className="text-base font-semibold text-gray-900">{title} <span className="font-normal text-gray-400">{rows.length}</span></h3>
      {rows.length ? <ul className="mt-2">{rows.map((s) => <Stock key={s.ticker} s={s} today={today} />)}</ul> : <p className="mt-2 text-sm text-gray-500">None right now.</p>}
    </Card>
  )
}

export default function Trending() {
  const { data, loading, error } = useAsync(() => api.morning(), [])
  const [view, setView] = useState<View>('reason')
  const today = useToday('trending')
  if (loading) return <Spinner label="Loading trending stocks…" />
  if (error) return <ErrorBanner message={error} />
  const d = data?.trending
  const header = <PageHeader title="Trending with news" subtitle="Step 3: which stocks are moving, and whether there is a real reason. Ready before the open." />
  if (!d) return <div>{header}<Card className="p-4"><p className="text-sm text-gray-500">This page has not been built yet. The next morning run retries it.</p></Card></div>
  const order = { solid: 0, explained: 1, industry: 2, other: 3, none: 4 }
  const pick = (v: View, side: 1 | -1) => d.rows.filter((r) => r.side === side && IN[v].includes(r.grade)).sort((a, b) => order[a.grade] - order[b.grade])
  const count = (v: View) => pick(v, 1).length + pick(v, -1).length
  const tabs: [View, string][] = [['reason', 'With a reason'], ['industry', 'Moving with the industry'], ['unexplained', 'No clear reason'], ['all', 'All']]
  const shorts = d.rows.filter((r) => r.tested_short)
  const passed = d.evidence.filter((e) => e.passed)
  return (
    <div className="space-y-4">
      {header}
      <TodayNote t={today} />
      <Card className="p-5">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-gray-900">What can be traded from this</h2>
          {d.failed_at && <Badge tone="amber">refresh failed, showing {time(d.generated_at)} PT</Badge>}
        </div>
        <dl className="mt-3 grid gap-4 text-sm md:grid-cols-2">
          <div><dt className="font-semibold text-emerald-800">Buys</dt>
            <dd className="mt-1 text-gray-700">{passed.some((e) => e.side === 'buy') ? 'One buy setup held up in our test before costs; see the table below.' : 'No buy setup from news held up in our test. Buying a stock after it jumped on good news did no better than buying the average stock.'}</dd></div>
          <div><dt className="font-semibold text-red-800">Shorts</dt>
            <dd className="mt-1 text-gray-700">{shorts.length ? <>Jumped 10%+ in the last session with no story, the one setup that held up, before costs and without the news filter used here: {shorts.map((s, i) => <span key={s.ticker}>{i > 0 && ', '}<Link to={`/research?ticker=${s.ticker}`} className="font-semibold text-indigo-700 hover:underline">{s.ticker}</Link></span>)}.</>
              : 'One setup held up, before costs: a stock that jumps 10%+ in a day with no story tends to fall back over the next month. None in the last session.'}</dd></div>
        </dl>
        {d.evidence.length > 0 && (
          <details className="mt-3 border-t border-gray-100 pt-3 text-sm">
            <summary className="cursor-pointer font-medium text-gray-700">What we tested: result after one month</summary>
            <div className="overflow-x-auto"><table className="tnum mt-2 w-full min-w-[640px] text-xs">
              <thead><tr className="text-right text-gray-500"><th className="py-1 text-left font-medium">Setup</th><th className="px-2 font-medium">Trades</th><th className="px-2 font-medium">Against the average stock</th><th className="px-2 font-medium">Against S&P 500</th><th className="px-2 font-medium">Won</th><th className="pl-2 font-medium">Passed</th></tr></thead>
              <tbody>{d.evidence.map((e) => (
                <tr key={e.label} className="border-t border-gray-100 text-right text-gray-700"><td className="py-1.5 text-left"><b className={e.side === 'buy' ? 'text-emerald-800' : 'text-red-800'}>{e.side === 'buy' ? 'Buy' : 'Short'}</b> {e.label}</td>
                  <td className="px-2">{e.n.toLocaleString()}</td><td className={`px-2 ${tone(e.vs_average)}`}>{pct(e.vs_average)}</td><td className={`px-2 ${tone(e.vs_spy)}`}>{pct(e.vs_spy)}</td><td className="px-2">{(e.win * 100).toFixed(0)}%</td><td className="pl-2">{e.passed ? 'yes' : 'no'}</td></tr>
              ))}</tbody></table></div>
            <p className="mt-2 text-xs text-gray-500">Entry at the next open. Earnings setups cover 2014 to 2026, the others 2021 to 2026. "Won" is against the S&P 500. We also tried one week and three months, 18 tests in all, and one passed. That short is a modest edge: against the S&P 500 it lost in 2023 and 2025, and the single worst trade lost more than nine times its size, so it needs a plan for being wrong.</p>
          </details>
        )}
        <p className="mt-3 text-xs text-gray-400">{d.scanned.toLocaleString()} stocks trading $20M+ a day. In play: a move of 3% since the close, 5% in the last session or 10% in 5 days; half that for companies above $50 billion. Closing prices of {d.last_session}, built {time(d.generated_at)} PT.</p>
      </Card>

      {d.groups.length > 0 && (
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-gray-900">Whole industries on the move</h3>
          <ul className="mt-2 grid gap-x-6 gap-y-1.5 text-sm md:grid-cols-2">{d.groups.map((g) => (
            <li key={g.industry + g.side} className="text-gray-700"><b className={g.side > 0 ? 'text-emerald-700' : 'text-red-700'}>{g.count} {g.side > 0 ? 'rising' : 'falling'}</b> in {g.industry} <span className="text-xs text-gray-400">{g.tickers.slice(0, 6).join(', ')}</span></li>
          ))}</ul>
        </Card>
      )}

      <div className="flex w-fit max-w-full flex-wrap rounded-lg border border-gray-200 bg-white p-0.5 text-sm">
        {tabs.map(([k, label]) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)} className={`rounded-md px-3 py-1 ${view === k ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{label} ({count(k)})</button>)}
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Side title="Rising" rows={pick(view, 1)} today={today} /><Side title="Falling" rows={pick(view, -1)} today={today} />
      </div>
      <p className="text-xs text-gray-500">Bold reasons are company events: results, contracts, drug decisions, changes at the top, takeovers, and for falls share sales and legal trouble. Opinion pieces and market-size reports are left out. Headlines are sorted by fixed rules, so check the story before you act on it. Times are PT.</p>
    </div>
  )
}
