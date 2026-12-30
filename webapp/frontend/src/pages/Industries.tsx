import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import { heat, move, MovesTable, PERIODS, Range, TodayCell } from '../components/BoardPanel'
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from '../components/ui'
import { TodayNote } from '../components/TodayBits'
import { api, type IndustryRow, type IndustryStock, type TodayMoves } from '../lib/api'
import { todayName, useToday } from '../lib/useToday'
import { pct, tone } from '../lib/macro'
import { useAsync } from '../lib/useAsync'

const share = (v: number | null) => (v == null ? '—' : `${(v * 100).toFixed(0)}%`)
const time = (iso: string) => new Date(iso).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

function Stocks({ title, rows, today }: { title: string; rows: IndustryStock[]; today: TodayMoves | null }) {
  if (!rows.length) return null
  return (
    <div className="min-w-0">
      <div className="text-xs font-semibold text-gray-700">{title}</div>
      <table className="tnum mt-1 w-full text-xs">
        <thead><tr className="text-right text-gray-500">
          <th className="text-left font-medium">Stock</th>{today?.on && <th className="px-1.5 font-semibold text-gray-900">{todayName(today)}</th>}<th className="px-1.5 font-medium">Pre-market</th>
          {(['1D', '5D', '1M', '3M'] as const).map((p) => <th key={p} className="px-1.5 font-medium">{p}</th>)}<th className="pl-1.5 font-medium">200-day avg</th>
        </tr></thead>
        <tbody>{rows.map((s) => (
          <tr key={s.ticker} className="border-t border-gray-200 text-right">
            <td className="max-w-44 truncate py-1 text-left"><Link to={`/research?ticker=${s.ticker}`} className="font-semibold text-indigo-700 hover:underline">{s.ticker}</Link> <span className="text-gray-500">{s.name}</span></td>
            {today?.on && <td className={`px-1.5 ${tone(today.values[s.ticker]?.move)}`}>{pct(today.values[s.ticker]?.move)}</td>}
            <td className={`px-1.5 ${tone(s.now)}`}>{s.now == null ? '' : pct(s.now)}</td>
            {(['1D', '5D', '1M', '3M'] as const).map((p) => <td key={p} className={`px-1.5 ${tone(s[p])}`}>{pct(s[p])}</td>)}
            <td className="pl-1.5 text-gray-600">{s.above_200 == null ? '—' : s.above_200 ? 'above' : 'below'}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

type Fund = { ticker: string; weak: boolean }

function IndustryTable({ rows, funds, today }: { rows: IndustryRow[]; funds: Record<string, Fund>; today: TodayMoves | null }) {
  const [open, setOpen] = useState<string | null>(null)
  const early = rows.some((r) => r.now != null)
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="tnum w-full min-w-[1000px] text-[13px]">
        <thead><tr className="text-right text-xs text-gray-500">
          <th className="py-1 text-left font-medium">Industry</th><th className="px-2 text-left font-medium" title="The fund that trades closest to this industry. Grey: it follows it poorly.">ETF</th><th className="px-2 font-medium" title="Place among all industries, by return from six months ago to one month ago">Rank</th>
          {today?.on && <th className="px-2 font-semibold text-gray-900">{todayName(today)}</th>}
          {early && <th className="px-2 font-medium" title="Change from the last close to this morning, before the open">Pre</th>}
          {PERIODS.map((p) => <th key={p} className="px-2 font-medium">{p}</th>)}
          <th className="px-2 font-medium" title="Share of its stocks above their 50-day average">Above 50-day</th><th className="pl-2 font-medium">1-year range</th>
        </tr></thead>
        <tbody>{rows.map((r) => (
          <Fragment key={r.id}>
            <tr className="border-t border-gray-100 text-right">
              <td className="py-1 pr-3 text-left">
                <button type="button" aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? null : r.id)} className="text-left font-medium text-gray-800 hover:text-indigo-700">
                  <span className="mr-1 inline-block w-3 text-gray-400">{open === r.id ? '▾' : '▸'}</span>{r.name}
                </button>
                <div className="pl-4 text-xs text-gray-400">{r.sector}, {r.members} stocks</div>
              </td>
              <td className={`px-2 text-left ${funds[r.name]?.weak ? 'text-gray-400' : 'font-semibold text-gray-800'}`} title={funds[r.name]?.weak ? 'Follows this industry poorly' : undefined}>{funds[r.name]?.ticker ?? '—'}</td>
              <td className="px-2 text-gray-700">{r.rank == null ? '—' : Math.round(r.rank * 100)}</td>
              {today?.on && <TodayCell r={r} id={`industry:${r.id}`} today={today} />}
              {early && <td className={`px-2 ${tone(r.now)}`}>{r.now == null ? '' : pct(r.now)}</td>}
              {PERIODS.map((p) => <td key={p} className={`px-2 ${heat(r.moves[p], r.z[p], false)}`} title={r.z[p] != null ? `${Math.abs(r.z[p]!).toFixed(1)} times its normal ${p} move` : undefined}>{move(r.moves[p], 'pct')}</td>)}
              <td className="px-2 text-gray-600">{share(r.breadth)}</td><td className="pl-2"><Range v={r.range} /></td>
            </tr>
            {open === r.id && (
              <tr><td colSpan={PERIODS.length + 7} className="bg-gray-50 p-3">
                {r.best.length + r.worst.length === 0 ? <p className="text-xs text-gray-500">No actively traded stock above $2 billion here.</p> : (
                  <div className="grid gap-6 lg:grid-cols-2">
                    <Stocks title={r.worst.length ? 'Strongest over 3 months' : 'Stocks above $2 billion'} rows={r.best} today={today} /><Stocks title="Weakest over 3 months" rows={r.worst} today={today} />
                  </div>
                )}
              </td></tr>
            )}
          </Fragment>
        ))}</tbody>
      </table>
    </div>
  )
}

type View = 'strong' | 'weak' | 'all'

export default function Industries() {
  const { data, loading, error } = useAsync(() => api.morning(), [])
  const today = useToday('industries')
  const [view, setView] = useState<View>('strong')
  const [sector, setSector] = useState('')
  if (loading) return <Spinner label="Loading industries…" />
  if (error) return <ErrorBanner message={error} />
  const d = data?.industries
  const header = <PageHeader title="Industry view" subtitle="Step 2: which industries lead and lag, and the stocks behind them. Ready before the open." />
  if (!d) return <div>{header}<Card className="p-4"><p className="text-sm text-gray-500">The industry view has not been built yet. The next morning run retries it.</p></Card></div>
  const strong = d.industries.filter((r) => r.side === 'strong')
  const weak = d.industries.filter((r) => r.side === 'weak').reverse()
  const shown = (view === 'strong' ? strong : view === 'weak' ? weak : d.industries).filter((r) => !sector || r.sector === sector)
  const tabs: [View, string][] = [['strong', `Strongest (${strong.length})`], ['weak', `Weakest (${weak.length})`], ['all', `All (${d.industries.length})`]]
  const funds: Record<string, Fund> = Object.fromEntries((data?.correlation?.etfs ?? []).flatMap((e) => e.industries.map((i) => [i.name, { ticker: e.ticker, weak: i.weak }])))
  const names = (rows: IndustryRow[]) => rows.slice(0, 6).map((r) => r.name).join(', ')
  return (
    <div className="space-y-4">
      {header}
      <TodayNote t={today} />
      <Card className="p-5">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-gray-900">Where to look</h2>
          <Badge tone={d.tilt ? 'green' : 'amber'}>{d.tilt ? 'industry strength counts' : 'industry strength does not count now'}</Badge>
          {d.failed_at && <Badge tone="amber">refresh failed, showing {time(d.generated_at)} PT</Badge>}
        </div>
        <p className="mt-2 text-sm text-gray-800">
          {d.tilt ? 'Look for buys in the strongest industries and shorts in the weakest.' : 'Do not favour strong industries over weak ones right now. Judge each stock on its own, buys and shorts alike.'}{' '}
          The average industry is {Math.abs(d.tide * 100).toFixed(1)}% {d.tide > 0 ? 'above' : 'below'} its 200-day average, and {d.rising} of {d.counted} industries rose over the past month.
        </p>
        <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-xs font-semibold text-emerald-800">Strongest</dt><dd className="text-gray-700">{names(strong)}</dd></div>
          <div><dt className="text-xs font-semibold text-red-800">Weakest</dt><dd className="text-gray-700">{names(weak)}</dd></div>
        </dl>
        <p className="mt-3 border-t border-gray-100 pt-3 text-xs text-gray-500">
          Tested on 2000 to 2026: with the average industry above its 200-day average, the strongest fifth beat the weakest fifth by 0.7% over the next month and 1.7% over three. Below it, the weakest came out ahead, by 1.1% and 2.0%. Both are below our bar for a trading signal, and since 2021 the one-month edge has been close to zero. Use it to choose where to look, not what to trade.
        </p>
        <p className="mt-1 text-xs text-gray-400">Closing prices of {d.last_session}, built {time(d.generated_at)} PT.</p>
      </Card>

      <Card className="p-4">
        <h3 className="text-base font-semibold text-gray-900">Sectors</h3>
        <p className="mt-1 text-xs text-gray-500">The standard sector funds, best month first. "Above 50-day" is the share of all stocks in the sector above their 50-day average. Shading means the move is large for that sector: light is 1 to 2 times normal, dark is more than 2 times.</p>
        <MovesTable groups={[{ name: '', rows: d.sectors.map((s) => ({ ...s, name: `${s.name} (${s.fund})`, note: share(s.breadth) })) }]} noteTitle="Above 50-day" today={today} />
      </Card>

      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-gray-900">Industries</h3>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <div className="flex rounded-lg border border-gray-200 p-0.5">
              {tabs.map(([k, label]) => (
                <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)} className={`rounded-md px-3 py-1 ${view === k ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{label}</button>
              ))}
            </div>
            <select aria-label="Sector" value={sector} onChange={(e) => setSector(e.target.value)} className="rounded-lg border border-gray-200 px-2 py-1.5 text-gray-700">
              <option value="">All sectors</option>{d.sectors.map((s) => <option key={s.id}>{s.name}</option>)}
            </select>
          </div>
        </div>
        <p className="mt-1 text-xs text-gray-500">Every stock counts the same. Rank runs from 100 (strongest) to 1, by the return from six months ago to one month ago. The ETF is the fund closest to it, in grey when it follows the industry poorly. Click an industry for its stocks.</p>
        {d.unusual.length > 0 && (
          <div className="mt-3 rounded-lg bg-gray-50 p-3">
            <div className="text-xs font-semibold text-gray-700">What stands out</div>
            <ul className="mt-1 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
              {d.unusual.map((u) => <li key={u.name} className="text-gray-700">{u.name} <b className={`tnum ${tone(u.move)}`}>{pct(u.move)}</b> {{ '1D': 'in a day', '5D': 'in 5 days', '1M': 'in a month' }[u.period]}, {Math.abs(u.z).toFixed(1)}x normal</li>)}
            </ul>
          </div>
        )}
        {shown.length ? <IndustryTable rows={shown} funds={funds} today={today} /> : <p className="mt-3 text-sm text-gray-500">None in this sector.</p>}
      </Card>

      <section>
        <div className="mb-3 mt-6 flex flex-wrap items-baseline gap-x-3">
          <h3 className="text-base font-semibold text-gray-900">News by sector</h3>
          <span className="text-xs text-gray-400">Past 4 days, newest first. Times are PT.{!d.news_ok && <span className="text-amber-700"> Several news sources did not answer.</span>}</span>
        </div>
        <div className="grid items-start gap-4 md:grid-cols-2 xl:grid-cols-3">
          {d.sectors.filter((s) => d.news[s.name]?.length).map((s) => (
            <Card key={s.id} className="p-4">
              <div className="flex items-baseline justify-between gap-2"><h4 className="text-sm font-semibold text-gray-900">{s.name}</h4><span className={`tnum text-xs font-medium ${tone(s.moves['5D'])}`}>{pct(s.moves['5D'])} in 5 days</span></div>
              <ul className="mt-2 space-y-2 text-sm">{d.news[s.name].map((a) => (
                <li key={a.link}><a href={a.link} target="_blank" rel="noreferrer" className="text-gray-800 hover:text-indigo-700 hover:underline">{a.title}</a> <span className="text-xs text-gray-400">{a.source}, {time(a.at)}</span></li>
              ))}</ul>
            </Card>
          ))}
        </div>
      </section>
    </div>
  )
}
