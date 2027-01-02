import { Link } from 'react-router-dom'
import { api, type BuyIdea, type FocusResponse, type Headline, type PlansResponse } from '../lib/api'
import { Stamp } from '../components/Register'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct, mktcap } from '../lib/format'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'
import { News, Spark } from '../components/StockBits'

const LISTS: Record<number, string> = { 2: '1–3 day', 4: '10–30 day' }

function day(d: string | null | undefined): string {
  if (!d) return '—'
  return new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
}

function Row({ n, l, news }: { n: number; l: Idea; news?: Headline }) {
  return (
    <tr className="border-t border-gray-100 align-top">
      <td className="tnum py-3 pl-5 pr-2 text-sm text-gray-400">{n}</td>
      <td className="px-2 py-3">
        <div className="font-semibold text-gray-900">{l.ticker}</div>
        <div className="max-w-[190px] truncate text-xs text-gray-500" title={l.name}>{l.name}</div>
        <div className="text-xs text-gray-400">{mktcap(l.market_cap)}{l.dollar_volume ? ` · ${mktcap(l.dollar_volume)} a day` : ''}</div>
      </td>
      <td className="px-2 py-3"><Spark values={l.chart} /></td>
      <td className="px-2 py-3 text-sm text-gray-700">
        {l.why.join(' · ')}
        {news && <News h={news} />}
        <div className="mt-1 flex flex-wrap gap-1.5">
          {l.report_date && <Badge tone="amber">reports {day(l.report_date)}</Badge>}
          {l.also?.map((b) => <Badge key={b}>also on the {LISTS[b] ?? b} list</Badge>)}
        </div>
      </td>
      <td className="tnum px-2 py-3 text-right text-sm font-medium text-gray-900">{usd(l.close, 2)}</td>
      <td className="tnum px-2 py-3 text-right text-sm text-red-700">{l.stop == null ? '—' : <>{usd(l.stop, 2)}<div className="text-xs text-gray-400">{signedPct(l.stop / l.close - 1, 0)}</div></>}</td>
      <td className="tnum py-3 pl-2 pr-5 text-right text-sm text-emerald-700">{l.target == null ? '—' : <>{usd(l.target, 2)}<div className="text-xs text-gray-400">{signedPct(l.target / l.close - 1, 0)}</div></>}</td>
    </tr>
  )
}

function Record({ f }: { f: FocusResponse }) {
  const { live, replayed, sessions_used, sessions, frozen_from, open } = f.record
  const s = live.n > 0 ? live : replayed
  const max = Math.max(0.01, ...f.days.map((d) => Math.abs(d.vs_spy)))
  return (
    <Card className="mb-5 p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="text-sm font-semibold text-gray-900">How the short list has done</div>
        <div className="text-xs text-gray-500">Rule frozen from {day(frozen_from)} · session {sessions_used} of {sessions}</div>
      </div>
      {s.n === 0 ? <div className="mt-2 text-sm text-gray-500">No finished picks yet.</div> : (
        <div className="mt-4 grid grid-cols-1 gap-6 md:grid-cols-[1.2fr_1fr]">
          <div>
            <div className="grid grid-cols-3 gap-4">
              {([['Average gain', signedPct(s.ret ?? 0), s.ret ?? 0], ['Against the S&P', signedPct(s.vs_spy ?? 0), s.vs_spy ?? 0]] as [string, string, number][]).map(([k, v, n]) => (
                <div key={k}><div className="text-xs text-gray-500">{k}</div>
                  <div className={`tnum text-xl font-semibold ${n >= 0 ? 'text-emerald-700' : 'text-red-700'}`}>{v}</div></div>
              ))}
              <div><div className="text-xs text-gray-500">Picks that gained</div>
                <div className="tnum text-xl font-semibold text-gray-900">{Math.round((s.win ?? 0) * 100)}%</div></div>
            </div>
            <div className="mt-3 text-xs leading-relaxed text-gray-500">
              {s.n} finished picks from {s.lists} daily lists, {day(s.first)} to {day(s.last)}; {s.lists_won} lists beat the S&amp;P.
              Worst single pick {signedPct(s.worst ?? 0, 0)}. {open} still running.
              {live.n === 0 && <span className="font-medium text-amber-700"> These days came before the rule was frozen, so they are a preview, not proof.</span>}
            </div>
          </div>
          <div>
            <div className="text-xs text-gray-500">Each day&apos;s list against the S&amp;P (pale = still running)</div>
            <div className="mt-2 flex h-20 items-center gap-1" role="img" aria-label="Result of each daily list against the S&P">
              {f.days.slice(-60).map((d) => {
                const h = Math.max(2, (Math.abs(d.vs_spy) / max) * 38)
                const up = d.vs_spy >= 0
                return (
                  <div key={d.as_of} className="flex h-full max-w-[18px] flex-1 flex-col" title={`${day(d.as_of)}: ${signedPct(d.vs_spy)} against the S&P${d.done ? '' : ' so far'}`}>
                    <div className="flex h-1/2 items-end">{up && <div className={`w-full rounded-t-sm bg-emerald-600 ${d.done ? '' : 'opacity-40'}`} style={{ height: h }} />}</div>
                    <div className="flex h-1/2 items-start border-t border-gray-300">{!up && <div className={`w-full rounded-b-sm bg-red-500 ${d.done ? '' : 'opacity-40'}`} style={{ height: h }} />}</div>
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      )}
    </Card>
  )
}

const SHOW = 10
type Idea = BuyIdea & { also?: number[] }

function Ideas({ rows, news }: { rows: Idea[]; news?: Record<string, Headline> }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px]">
        <thead>
          <tr className="text-left text-xs text-gray-500">
            <th className="py-3 pl-5 pr-2 font-medium">#</th><th className="px-2 font-medium">Stock</th>
            <th className="px-2 font-medium">30 sessions</th><th className="px-2 font-medium">Why it&apos;s here</th>
            <th className="whitespace-nowrap px-2 text-right font-medium">Last close</th><th className="px-2 text-right font-medium">Stop</th>
            <th className="pl-2 pr-5 text-right font-medium">Target</th>
          </tr>
        </thead>
        <tbody>{rows.map((l, i) => <Row key={l.ticker} n={i + 1} l={l} news={news?.[l.ticker]} />)}</tbody>
      </table>
    </div>
  )
}

function Buys({ p }: { p: PlansResponse }) {
  const buys = p.today?.buys ?? [], dips = p.tracks.find((x) => x.key === 'dips'), below = p.today != null && p.today.spy_vs_200 <= 0
  return (
    <Card className="mb-5">
      <div className="px-5 pt-4">
        <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-semibold text-gray-900">Buys</h2><Badge tone="green">{Math.min(buys.length, SHOW)} ideas</Badge><Stamp k="practice.dips" /></div>
        <p className="mt-1 text-sm text-gray-600">Leading stocks resting 5 to 15% below their high, in strong industries. Hold up to {p.hold} sessions.
          {dips && ` Tested since ${dips.past.since}: ${Math.round(dips.past.win * 100)}% gained, ${signedPct(dips.past.vs_spy ?? 0)} against the S&P, which could still be luck.`}</p>
      </div>
      {buys.length ? <Ideas rows={buys.slice(0, SHOW)} /> : (
        <p className="px-5 py-4 text-sm text-gray-700">{below
          ? 'No buys today: the S&P 500 is below its 200-day average, and this rule only buys above it.'
          : 'No stock matches the buy rule today.'} <Link to="/trending" className="font-medium text-indigo-600 hover:underline">See stocks rising on solid news</Link>.</p>
      )}
      {buys.length > SHOW && <p className="px-5 pb-4 text-xs text-gray-500">The {SHOW} strongest over six months. All {buys.length} are under <Link to="/practice" className="font-medium text-indigo-600 hover:underline">Practice trades</Link>.</p>}
    </Card>
  )
}

export default function Focus() {
  const { data, loading, error } = useAsync(() => api.focus(), [])
  const plans = useAsync(() => api.practicePlans(), [])
  const news = useAsync(() => api.running(), [])
  const as_of = plans.data?.today?.as_of ?? data?.as_of
  return (
    <div>
      <PageHeader title="Today" subtitle={as_of ? `Buy and short ideas after ${day(as_of)}'s close, for the next open` : 'Buy and short ideas for the next open'} />
      {(loading || plans.loading) && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}
      {plans.error && <ErrorBanner message={String(plans.error)} />}
      {plans.data && !plans.data.available && <Empty message="The buy ideas are built after the next evening run." />}
      {plans.data?.available && <Buys p={plans.data} />}
      {data && !data.available && <Empty message="The short ideas are built after the next evening run." />}
      {data?.available && (
        <>
          <Card className="mb-5">
            <div className="px-5 pt-4">
              <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-semibold text-gray-900">Shorts</h2><Badge tone="red">{data.leads.length} ideas</Badge><Stamp k="practice.strongest" /></div>
              <p className="mt-1 text-sm text-gray-600">Stocks that ran up too fast. Hold up to {data.hold} sessions. Many are small, so check that your broker can short them.</p>
            </div>
            {data.leads.length ? <Ideas rows={data.leads} news={news.data?.available ? news.data.list_headlines : undefined} /> : <p className="px-5 py-4 text-sm text-gray-700">No short qualified in the latest session.</p>}
          </Card>
          <Record f={data} />
          <div className="text-xs leading-relaxed text-gray-500">
            Stops and targets are guides. The test results assume entering at the next open and leaving at the close after the full hold.
            Stocks that have just run up, or missed on earnings, tend to lag over the next week: the signal put them in the right order over 13 years, before costs. After costs the shorts are not proven, and single losses were several times the stake.
            Both lists are followed under <Link to="/practice" className="font-medium text-indigo-600 hover:underline">Practice trades</Link>.
          </div>
        </>
      )}
    </div>
  )
}
