import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api, type FocusLead, type FocusResponse, type Headline } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct, mktcap } from '../lib/format'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'
import { News, Spark } from '../components/StockBits'

const LISTS: Record<number, string> = { 2: '1–3 day', 4: '10–30 day' }

function day(d: string | null | undefined): string {
  if (!d) return '—'
  return new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
}

function Row({ l, news }: { l: FocusLead; news?: Headline }) {
  return (
    <tr className="border-t border-gray-100 align-top">
      <td className="tnum py-3 pl-5 pr-2 text-sm text-gray-400">{l.rank}</td>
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
          {l.also.map((b) => <Badge key={b}>also on the {LISTS[b] ?? b} list</Badge>)}
        </div>
      </td>
      <td className="tnum px-2 py-3 text-right text-sm font-medium text-gray-900">{usd(l.close, 2)}</td>
      <td className="tnum px-2 py-3 text-right text-sm text-red-700">{usd(l.stop, 2)}<div className="text-xs text-gray-400">{signedPct(l.stop / l.close - 1, 0)}</div></td>
      <td className="tnum py-3 pl-2 pr-5 text-right text-sm text-emerald-700">{usd(l.target, 2)}<div className="text-xs text-gray-400">{signedPct(l.target / l.close - 1, 0)}</div></td>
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

function Ideas({ title, badge, note, leads, news, empty }: { title: string; badge: ReactNode; note: string; leads: FocusLead[]; news: { [ticker: string]: Headline }; empty: string }) {
  return (
    <Card className="mb-5 overflow-x-auto">
      <div className="px-5 pb-1 pt-4">
        <div className="flex items-center gap-2"><h2 className="text-sm font-semibold text-gray-900">{title}</h2>{badge}</div>
        <p className="mt-1 text-sm text-gray-600">{note}</p>
      </div>
      {leads.length === 0 ? <Empty message={empty} /> : (
        <table className="w-full">
          <thead>
            <tr className="text-left text-xs text-gray-500">
              <th className="py-3 pl-5 pr-2 font-medium">#</th><th className="px-2 font-medium">Stock</th>
              <th className="px-2 font-medium">30 sessions</th><th className="px-2 font-medium">Why it&apos;s here</th>
              <th className="whitespace-nowrap px-2 text-right font-medium">Last close</th><th className="px-2 text-right font-medium">Stop</th>
              <th className="pl-2 pr-5 text-right font-medium">Target</th>
            </tr>
          </thead>
          <tbody>{leads.map((l) => <Row key={l.ticker} l={l} news={news[l.ticker]} />)}</tbody>
        </table>
      )}
    </Card>
  )
}

export default function Focus() {
  const { data, loading, error } = useAsync(() => api.focus(), [])
  const news = useAsync(() => api.running(), [])
  return (
    <div>
      <PageHeader title="Today's list" subtitle={data?.available && data.as_of
        ? `The strongest buys and shorts after ${day(data.as_of)}'s close, each held up to ${data.hold} sessions`
        : 'The strongest buys and shorts'} />
      {loading && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}
      {data && !data.available && <Empty message="The list is built after the next evening run." />}
      {data?.available && (
        <>
          <Ideas title="Buy ideas" badge={<Badge tone="amber">Not proven yet</Badge>} leads={data.buys} news={news.data?.available ? news.data.list_headlines : {}}
            note="Stocks that fell sharply but have good earnings. Over 13 years this list gained in every period, but did not reliably beat the S&P. Use it for practice."
            empty="No buys for this session." />
          <Ideas title="Short ideas" badge={<Badge tone="green">Passed testing</Badge>} leads={data.leads} news={news.data?.available ? news.data.list_headlines : {}}
            note="Stocks that ran up fast. Over 13 years this list beat the S&P when held 5 sessions without a stop. A squeeze can cost more than you put in."
            empty="No tested short qualified in the latest session." />
          <Record f={data} />
          <div className="text-xs leading-relaxed text-gray-500">
            The record assumes selling short at the next open and buying back at the close {data.hold} sessions after the list date,
            without the stop or target. Stops limit a big loss, but in testing they cost about half the shorts&apos; edge. The buys&apos;
            results are on <Link to="/practice" className="font-medium text-indigo-600 hover:underline">Practice trades</Link>. More ideas are under{' '}
            <Link to="/horizons" className="font-medium text-indigo-600 hover:underline">All ideas</Link>.
          </div>
        </>
      )}
    </div>
  )
}
