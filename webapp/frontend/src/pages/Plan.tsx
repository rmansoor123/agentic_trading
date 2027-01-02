import { Link } from 'react-router-dom'
import { api, type MorningPlan, type NewsTrade, type PlanCard, type PlanMove, type PlanPick } from '../lib/api'
import { BorrowOf, Stamp } from '../components/Register'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct, mktcap } from '../lib/format'
import { Card, PageHeader, Spinner, ErrorBanner, Empty } from '../components/ui'
import { News, Spark } from '../components/StockBits'

const day = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
const clock = (iso: string) => new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: 'America/Los_Angeles' })
const tone = (n: number | null | undefined) => (n == null ? 'text-gray-900' : n >= 0 ? 'text-emerald-700' : 'text-red-700')
const pacific = (t: string) => { const [h, m] = t.split(':').map(Number); const p = (h + 21) % 24; return `${p % 12 || 12}:${String(m).padStart(2, '0')} ${p < 12 ? 'AM' : 'PM'}` }

function Pick({ c, side }: { c: PlanCard; side: 'buy' | 'short' }) {
  const buy = side === 'buy', from = c.now?.price ?? c.close, at = (p: number | null) => (p == null ? '—' : usd(from * (1 + p), 2))
  return (
    <Card className="flex flex-col p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Link to={`/research?ticker=${c.ticker}`} className="text-lg font-semibold text-gray-900 hover:text-indigo-700">{c.ticker}</Link>
          <div className="truncate text-sm text-gray-600" title={c.name}>{c.name}</div>
          <div className="text-xs text-gray-500">{c.industry ?? 'Industry unknown'}{c.market_cap ? ` · ${mktcap(c.market_cap)}` : ''}</div>
        </div>
        <Spark values={c.chart} tone={buy ? '#047857' : '#dc2626'} />
      </div>
      {c.now?.skip && <div role="note" className="mt-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900">Skip today: {c.now.skip}</div>}
      <dl className="tnum mt-4 grid grid-cols-3 gap-3 text-sm">
        <div><dt className="text-xs text-gray-500">{c.now ? 'Price now' : 'Last close'}</dt><dd className="font-semibold text-gray-900">{usd(from, 2)}</dd>
          {c.now && <dd className={`text-xs ${tone(c.now.move)}`}>{signedPct(c.now.move)}</dd>}</div>
        <div><dt className="text-xs text-gray-500">{buy ? 'Stop' : 'Emergency stop'}</dt><dd className="font-semibold text-gray-900">{at(c.stop_pct)}</dd>
          {c.stop_pct != null && <dd className="text-xs text-gray-500">{signedPct(c.stop_pct, 0)}</dd>}</div>
        <div><dt className="text-xs text-gray-500">{c.target_pct == null ? 'Exit' : 'Target'}</dt><dd className="font-semibold text-gray-900">{c.target_pct == null ? day(c.exit_date) : at(c.target_pct)}</dd>
          <dd className="text-xs text-gray-500">{c.target_pct == null ? 'at the close' : signedPct(c.target_pct, 0)}</dd></div>
      </dl>
      <ul className="mt-4 list-disc space-y-1 pl-4 text-sm text-gray-700">{c.why.map((w) => <li key={w}>{w[0].toUpperCase() + w.slice(1)}</li>)}</ul>
      {c.headline ? <div className="mt-2"><News h={c.headline} /></div> : <p className="mt-2 text-xs text-gray-500">No headline names it this week.</p>}
      <p className="mt-auto pt-3 text-xs text-gray-500">{buy ? 'Buy' : 'Short'} at the open{c.target_pct != null && `, out by the close on ${day(c.exit_date)}`}. From: {c.source.replace('Tested short', 'Short')}. <Stamp k={buy ? (c.source === 'Daily Book' ? 'plan.buy.book' : 'plan.buy.dip') : 'plan.short.score'} /></p>
      {!buy && <BorrowOf t={c.ticker} />}
    </Card>
  )
}

function Moves({ title, rows, to }: { title: string; rows: PlanMove[]; to: string }) {
  return (
    <div>
      <Link to={to} className="text-xs font-medium text-gray-500 hover:text-indigo-700">{title}</Link>
      <ul className="mt-1 space-y-1 text-sm">
        {rows.map((r) => (
          <li key={r.name} className="flex justify-between gap-3"><span className="min-w-0 truncate text-gray-900" title={r.name}>{r.name}</span>
            <span className={`tnum shrink-0 ${tone(r.move)}`}>{r.move == null ? '—' : signedPct(r.move, 0)}</span></li>
        ))}
      </ul>
    </div>
  )
}

function Side({ p, side }: { p: MorningPlan; side: 'buy' | 'short' }) {
  const rows = side === 'buy' ? p.buys : p.shorts
  return (
    <section className="mb-6">
      <h2 className="mb-3 text-lg font-semibold text-gray-900">{side === 'buy' ? 'Buy' : 'Short'} on price rules</h2>
      {rows.length ? <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">{rows.map((c) => <Pick key={c.ticker} c={c} side={side} />)}</div>
        : <Card className="p-5 text-sm text-gray-700">Nothing passed every check on this side today.</Card>}
    </section>
  )
}

function NewsCard({ t, side }: { t: NewsTrade; side: 'buy' | 'short' }) {
  return (
    <Card className="flex flex-col p-5">
      <div className="text-lg font-semibold text-gray-900">{t.title}</div>
      <div className="text-xs text-gray-500">{t.label}, {signedPct(t.middle, 1)} against the S&amp;P before the open</div>
      <News h={t.headline} />
      <table className="tnum mt-3 w-full text-sm">
        <thead><tr className="text-xs text-gray-500"><th className="pb-1 text-left font-medium">{side === 'buy' ? 'Buy' : 'Short'}</th><th className="pb-1 text-right font-medium">Before the open</th><th className="pb-1 text-right font-medium">Stop</th></tr></thead>
        <tbody>{t.stocks.map((s) => (
          <tr key={s.ticker} className="border-t border-gray-100">
            <td className="py-1.5"><Link to={`/research?ticker=${s.ticker}`} className="font-semibold text-gray-900 hover:text-indigo-700" title={s.name}>{s.ticker}</Link></td>
            <td className="text-right">{usd(s.price, 2)} <span className={`text-xs ${tone(s.gap)}`}>{signedPct(s.gap, 1)}</span></td>
            <td className="text-right">{usd(s.price * (1 + s.stop_pct), 2)} <span className="text-xs text-gray-500">{signedPct(s.stop_pct, 1)}</span></td>
          </tr>))}</tbody>
      </table>
    </Card>
  )
}

function NewsToday({ p }: { p: MorningPlan }) {
  const n = p.news && p.news.today === p.trade_date && p.news.buys ? p.news : null
  const part = (side: 'buy' | 'short') => {
    const rows = (side === 'buy' ? n?.buys : n?.shorts) ?? [], left = (side === 'buy' ? n?.buys_left : n?.shorts_left) ?? []
    return (
      <div className="mb-4">
        <h3 className="mb-2 text-sm font-semibold text-gray-900">{side === 'buy' ? 'Buy on news' : 'Short on news'}</h3>
        {rows.length > 0 ? <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-3">{rows.map((t) => <NewsCard key={t.title} t={t} side={side} />)}</div>
          : <Card className="p-4 text-sm text-gray-700">No {side === 'buy' ? 'rising' : 'falling'} group or stock had solid news this morning. The {side === 'buy' ? 'buys' : 'shorts'} further down come from price rules.</Card>}
        {left.length > 0 && <p className="mt-2 text-xs text-gray-500">Moving together, but left out: {left.map((x) => `${x.group} (${signedPct(x.middle, 1)}, ${x.why})`).join('; ')}.</p>}
      </div>
    )
  }
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-gray-900">News trades today</h2>
      <p className="mb-3 text-sm text-gray-600">Groups of stocks moving together on one story, then single stocks on solid news. Enter at the open, out by the same day's close.{n && ` Prices as of ${clock(n.generated_at)} PT.`}</p>
      {n ? <>{part('buy')}{part('short')}</> : <Card className="p-4 text-sm text-gray-700">The list for {day(p.trade_date)} is made before the open, from 5:45 AM PT.</Card>}
      <p className="mt-3 text-xs text-gray-500">Tested, and no edge found. Since 2014, trading with a group that moved together at the open came out even with the S&amp;P by the close. A news story behind the move did not help: in 1,200 group moves since 2021, buys with a story beat the S&amp;P by 0.1% a day, which is within luck, and shorts with a story trailed it by 0.5%. Use this list to see what is moving and why, not as a reason to trade. Every trade here is written down before the open and scored.</p>
    </section>
  )
}

function Record({ title, trades, summary }: { title: string; trades: PlanPick[]; summary: MorningPlan['summary'] }) {
  const done = trades.filter((t) => t.status !== 'waiting').reverse()
  const line = (k: 'buy' | 'short') => {
    const s = summary[k], name = k === 'buy' ? 'Buys' : 'Shorts'
    if (s.ret == null) return <p key={k}><span className="font-medium text-gray-900">{name}:</span> {s.waiting ? `${s.waiting} waiting for the open` : 'none yet'}</p>
    return <p key={k}><span className="font-medium text-gray-900">{name}:</span> {s.closed ? `${s.closed} closed` : `${s.open} open`}, average <span className={`tnum ${tone(s.ret)}`}>{signedPct(s.ret)}</span>, <span className={`tnum ${tone(s.vs_spy)}`}>{signedPct(s.vs_spy ?? 0)}</span> against the S&amp;P, {Math.round((s.win ?? 0) * 100)}% gained</p>
  }
  return (
    <Card className="mb-5 overflow-x-auto">
      <div className="space-y-1 px-5 py-4 text-sm text-gray-700"><h2 className="font-semibold text-gray-900">{title}</h2>{line('buy')}{line('short')}</div>
      {done.length > 0 && (
        <table className="w-full min-w-[640px] text-sm">
          <thead><tr className="border-t border-gray-100 text-xs text-gray-500"><th className="py-2 pl-5 text-left font-medium">Pick</th><th className="px-2 text-left font-medium">Chosen</th><th className="px-2 text-left font-medium">Status</th>
            <th className="px-2 text-right font-medium">Entry</th><th className="px-2 text-right font-medium">Last</th><th className="px-2 text-right font-medium">Gain</th><th className="pl-2 pr-5 text-right font-medium">Against S&amp;P</th></tr></thead>
          <tbody>{done.slice(0, 30).map((t) => (
            <tr key={t.as_of + t.side + t.ticker} className="border-t border-gray-100">
              <td className="py-2 pl-5"><span className="text-gray-500">{t.side === 'buy' ? 'Buy' : 'Short'}</span> <span className="font-semibold text-gray-900">{t.ticker}</span></td>
              <td className="px-2 text-gray-600">{day(t.as_of)}</td>
              <td className="px-2 text-gray-600">{t.status === 'no_fill' ? 'Did not trade' : t.status === 'open' ? `Day ${t.days}` : { stop: 'Stopped', target: 'Hit target', time: 'Time up' }[t.how ?? 'time']}</td>
              <td className="tnum px-2 text-right">{t.entry == null ? '—' : usd(t.entry, 2)}</td><td className="tnum px-2 text-right">{t.last == null ? '—' : usd(t.last, 2)}</td>
              <td className={`tnum px-2 text-right font-medium ${tone(t.ret)}`}>{t.ret == null ? '—' : signedPct(t.ret)}</td><td className={`tnum pl-2 pr-5 text-right ${tone(t.vs_spy)}`}>{t.vs_spy == null ? '—' : signedPct(t.vs_spy)}</td>
            </tr>))}</tbody>
        </table>
      )}
    </Card>
  )
}

export default function Plan() {
  const { data: p, loading, error } = useAsync(() => api.plan(), [])
  const old = p?.available && p.trade_date < new Date().toLocaleDateString('en-CA', { timeZone: 'America/New_York' })
  return (
    <div>
      <PageHeader title="Morning plan" subtitle={p?.available ? `For the open on ${day(p.trade_date)}. ${p.prices_at ? `Prices as of ${clock(p.prices_at)} PT.` : 'Pre-market prices are added at 5:45 AM PT.'}` : 'At most three buys and three shorts for the next open'} />
      {loading && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}
      {p && !p.available && <Empty message="The plan is built after the next evening run." />}
      {p?.available && (
        <>
          {old && <div role="note" className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">This plan was for {day(p.trade_date)}. The next one is built after the close.</div>}
          <Card className="mb-6 p-5">
            {p.macro && <p className="text-sm text-gray-700"><Link to="/market" className="font-semibold capitalize text-gray-900 hover:text-indigo-700">Market: {p.macro.label}</Link> <span className="tnum">({p.macro.score > 0 ? '+' : ''}{p.macro.score.toFixed(2)}{p.macro.week_ago != null && `, a week ago ${p.macro.week_ago > 0 ? '+' : ''}${p.macro.week_ago.toFixed(2)}`})</span>. {p.macro.stance}</p>}
            <div className="mt-4 grid grid-cols-1 gap-6 md:grid-cols-3">
              <Moves title="Strongest industries, 6 months" rows={p.industries.strong} to="/industries" />
              <Moves title="Weakest industries, 6 months" rows={p.industries.weak} to="/industries" />
              <Moves title="Strongest themes, 3 months" rows={p.themes} to="/themes" />
            </div>
            {p.economy.length > 0 && <p className="mt-4 border-t border-gray-100 pt-3 text-sm text-gray-700"><span className="font-medium text-gray-900">Due that day (PT):</span> {p.economy.map((e) => `${pacific(e.et_time)} ${e.event}`).join(' · ')}</p>}
          </Card>
          <NewsToday p={p} />
          <Side p={p} side="buy" />
          <Side p={p} side="short" />
          {p.news_trades && p.news_summary && p.news_trades.length > 0 && <Record title="How earlier news trades did" trades={p.news_trades} summary={p.news_summary} />}
          <Record title="How earlier plans did" trades={p.trades} summary={p.summary} />
          <div className="text-xs leading-relaxed text-gray-500">
            <p>None of these exact plans has been tested. The signal behind the short score put stocks in the right order over 13 years, before costs; the practice shorts built on it lost money on average after them, with rare huge losses. The dip buys beat the S&amp;P by 0.5% a trade since 2014, which could be luck. This plan has its own record from its first day, judged after 60 sessions.</p>
            {p.left_out.length > 0 && <p className="mt-2">Passed over: {p.left_out.map((x) => `${x.ticker} (${x.side}: ${x.why})`).join(', ')}.</p>}
          </div>
        </>
      )}
    </div>
  )
}
