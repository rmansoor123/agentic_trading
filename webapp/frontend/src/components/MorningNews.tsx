import { Link } from 'react-router-dom'
import { api, type EarlyMover, type MarketStory, type TodayMoves } from '../lib/api'
import { useToday } from '../lib/useToday'
import { plainReason, TodayMove } from './TodayBits'
import { useAsync } from '../lib/useAsync'
import { LABEL_TONE, pct, tone } from '../lib/macro'
import { Badge, Card, Empty } from './ui'

function pt(iso: string): string {
  return new Date(iso).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', weekday: 'short', hour: 'numeric', minute: '2-digit' }) + ' PT'
}

function Built({ at, failed }: { at?: string; failed?: string }) {
  if (!at) return null
  return <span className={`text-xs ${failed ? 'text-amber-700' : 'text-gray-400'}`}>{failed ? `refresh failed, from ${pt(at)}` : pt(at)}</span>
}

/** One line of the macro view on top of the brief; the whole of it is on the Market page. */
export function MacroStrip() {
  const { data: m } = useAsync(() => api.morning(), [])
  const v = m?.macro
  if (!v) return null
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        <span className="font-semibold text-gray-800">Macro view</span>
        <Badge tone={LABEL_TONE[v.label]}>{v.label}</Badge>
        <span className="tnum text-gray-600">score {v.score.toFixed(2)}, a week ago {v.week_ago.toFixed(2)}</span>
        <Built at={v.generated_at} failed={v.failed_at} />
        <Link to="/market" className="text-xs font-medium text-indigo-600 hover:underline">See all checks</Link>
      </div>
      <p className="mt-1 text-sm text-gray-600">{v.stance}</p>
      {(v.early.length > 0 || v.abroad.length > 0) && (
        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 border-t border-gray-100 pt-3 text-xs">
          {v.early.map((e) => <span key={e.ticker} className="text-gray-500">{e.name} <span className={`tnum font-medium ${tone(e.change)}`}>{pct(e.change)}</span></span>)}
          {v.abroad.map((e) => <span key={e.name} className="text-gray-500" title={`as of ${pt(e.at)}`}>{e.name} <span className={`tnum font-medium ${e.name === 'VIX' ? 'text-gray-800' : tone(e.change)}`}>{e.name === 'VIX' ? `${e.price.toFixed(1)} (${pct(e.change)})` : pct(e.change)}</span>{e.at.slice(0, 10) !== v.today && <span className="text-gray-400"> ({e.at.slice(5, 10)})</span>}</span>)}
        </div>
      )}
    </Card>
  )
}

function Story({ s }: { s: MarketStory }) {
  return (
    <li className="border-t border-gray-100 py-2 first:border-t-0">
      <a href={s.link} target="_blank" rel="noopener noreferrer" className="text-sm font-medium text-gray-900 hover:text-indigo-700 hover:underline">{s.title}</a>
      <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-gray-400">
        <Badge>{s.topic}</Badge><span>{s.sources.join(', ')}</span><span>{pt(s.at)}</span>
      </div>
    </li>
  )
}

function Movers({ title, rows, today }: { title: string; rows: EarlyMover[]; today: TodayMoves | null }) {
  return (
    <div>
      <div className="mb-1 text-xs font-medium uppercase tracking-wide text-gray-400">{title}</div>
      {rows.length === 0 ? <div className="text-sm text-gray-400">None</div> : (
        <ul>
          {rows.map((r) => (
            <li key={r.ticker} className="border-t border-gray-100 py-2 first:border-t-0">
              <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
                <span className="font-semibold text-gray-900">{r.ticker}</span>
                <span className={`tnum font-semibold ${tone(r.gap)}`} title="From the last close to this morning, before the open">{pct(r.gap)}</span>
                <span className="tnum text-gray-600">${r.price.toFixed(2)}</span>
                <span className="min-w-0 truncate text-xs text-gray-400">{r.name}</span>
                <span className="tnum text-xs text-gray-500"><TodayMove t={today} id={r.ticker} /></span>
                {r.giant && <Badge tone="indigo">giant</Badge>}
              </div>
              <div className="mt-0.5 text-xs text-gray-600">Why it's here: {r.gap > 0 ? 'up' : 'down'} {Math.abs(r.gap * 100).toFixed(1)}% before the open (needs {r.giant ? '1.5% above $50 billion' : '3%'}) on ${(r.dollars / 1e6).toFixed(1)}M traded</div>
              <div className="mt-0.5 text-xs text-gray-600">Reason: <span className={r.headline ? 'font-medium' : 'text-gray-400'}>{plainReason(r.label)}</span>
                {r.headline && <>: {r.headline.link.startsWith('https://')
                  ? <a href={r.headline.link} target="_blank" rel="noopener noreferrer" className="hover:text-indigo-700 hover:underline">{r.headline.title}</a>
                  : r.headline.title}</>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default function MorningNews() {
  const today = useToday('morning')
  const { data: m } = useAsync(() => api.morning(), [])
  if (!m) return null
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-4">
        <div className="mb-2 flex items-baseline justify-between gap-2">
          <div className="text-sm font-semibold text-gray-800">News moving the market</div>
          <Built at={m.news?.generated_at} failed={m.news?.failed_at} />
        </div>
        {!m.news ? <Empty message="No news for this morning yet" />
          : m.news.stories.length === 0 ? <Empty message="No market stories since the last close" />
          : <><p className="mb-1 text-xs text-gray-500">Why these: a headline since the last close that names a market topic. Ordered by the topic's weight, then by how many outlets carry it; at most 4 a topic.</p><ul>{m.news.stories.map((s) => <Story key={s.link} s={s} />)}</ul></>}
      </Card>
      <Card className="p-4">
        <div className="mb-2 flex items-baseline justify-between gap-2">
          <div className="text-sm font-semibold text-gray-800">Stocks moving since the last close</div>
          <Built at={m.movers?.generated_at} failed={m.movers?.failed_at} />
        </div>
        {!m.movers ? <Empty message="No pre-market prices for this morning yet" /> : (
          <div className="space-y-4">
            <Movers title="Up" rows={m.movers.up} today={today} />
            <Movers title="Down" rows={m.movers.down} today={today} />
            <p className="text-[11px] text-gray-400">
              From {m.movers.scanned.toLocaleString()} stocks trading $20M+ a day: moves of 3%+, or 1.5%+ in companies over $50B. Information, not a tested signal.
            </p>
          </div>
        )}
      </Card>
    </div>
  )
}
