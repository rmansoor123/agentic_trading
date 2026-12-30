import { Fragment, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api, type LastingKind, type LastingRow, type MarketDay, type MarketLive, type MarketMover, type MarketPersistence, type MarketTrend } from '../lib/api'
import { diverging } from '../lib/diverging'
import { useAsync } from '../lib/useAsync'
import { signedPct } from '../lib/format'
import { Card, PageHeader, Spinner, ErrorBanner, Empty, Stat } from '../components/ui'

const barColor = (v: number) => (v >= 0 ? '#2a78d6' : '#e34948')

// Colour follows the sector, never its rank: the seven largest SPY sectors own a fixed
// slot; the four smallest fold into "Other sectors" so the chart never needs a 9th hue.
const SECTOR_COLORS: Record<string, string> = {
  Technology: '#2a78d6',
  'Communication Services': '#eb6834',
  'Financial Services': '#1baf7a',
  Healthcare: '#eda100',
  'Consumer Cyclical': '#e87ba4',
  Industrials: '#008300',
  Energy: '#4a3aa7',
}
const OTHER = 'Other sectors'
const FUND_LINE = 'Index fund'
const OTHER_COLOR = '#9ca3af'

const pts = (v: number | null | undefined, dp = 2) =>
  v == null ? '—' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(dp)} pts`
const ret = (v: number | null | undefined, dp = 2) => (v == null ? '—' : signedPct(v, dp))

// ---- day view ------------------------------------------------------------------

function SectorBars({ day, fund }: { day: MarketDay; fund: string }) {
  const data = day.sectors.map((s) => ({ ...s, value: s.contrib * 100 }))
  return (
    <ResponsiveContainer width="100%" height={Math.max(220, data.length * 30)}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 56, top: 4, bottom: 4 }}>
        <CartesianGrid horizontal={false} stroke="#f1f5f9" />
        <XAxis type="number" tick={{ fontSize: 11, fill: '#9ca3af' }}
               tickFormatter={(v) => `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}`} />
        <YAxis type="category" dataKey="sector" width={170} tick={{ fontSize: 12, fill: '#374151' }} />
        <ReferenceLine x={0} stroke="#9ca3af" />
        <Tooltip
          cursor={{ fill: '#f8fafc' }}
          content={({ active, payload }) => {
            if (!active || !payload?.length) return null
            const s = payload[0].payload as (typeof data)[number]
            return (
              <div className="rounded-lg border border-gray-200 bg-white px-3 py-2 text-xs shadow">
                <div className="font-semibold text-gray-900">{s.sector}</div>
                <div className="tnum text-gray-700">Contribution to {fund}: {pts(s.contrib)}</div>
                {s.etf && <div className="tnum text-gray-500">{s.etf} return: {ret(s.etf_ret)}</div>}
              </div>
            )
          }}
        />
        <Bar dataKey="value" radius={4} barSize={16}
             label={{ position: 'right', fontSize: 11, fill: '#374151',
                      formatter: (v: unknown) => `${Number(v) >= 0 ? '+' : ''}${Number(v).toFixed(2)}` }}>
          {data.map((d) => <Cell key={d.sector} fill={barColor(d.value)} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

function MoversTable({ title, rows }: { title: string; rows: MarketMover[] }) {
  return (
    <Card className="p-5">
      <div className="mb-3 text-sm font-semibold text-gray-900">{title}</div>
      {rows.length === 0 ? <Empty message="No holdings data" /> : (
        <table className="tnum w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-gray-400">
              <th className="pb-2 font-medium">Stock</th>
              <th className="pb-2 pl-3 text-right font-medium">Weight</th>
              <th className="pb-2 pl-3 text-right font-medium">Return</th>
              <th className="pb-2 pl-3 text-right font-medium">Contribution</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.ticker} className="border-t border-gray-50">
                <td className="py-1.5">
                  <span className="font-semibold text-gray-900">{m.ticker}</span>
                  <span className="ml-2 text-xs text-gray-400">{m.name}</span>
                </td>
                <td className="py-1.5 pl-3 text-right text-gray-500">{(m.weight * 100).toFixed(2)}%</td>
                <td className="py-1.5 pl-3 text-right text-gray-700">{ret(m.ret)}</td>
                <td className="whitespace-nowrap py-1.5 pl-3 text-right font-medium text-gray-900">{pts(m.contrib)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}

function EtfGroups({ day, scale }: { day: MarketDay; scale: number }) {
  return (
    <div className="space-y-4">
      {day.groups.map((g) => (
        <div key={g.name}>
          <div className="mb-2 text-xs font-medium uppercase tracking-wide text-gray-500">{g.name}</div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
            {g.etfs.map((e) => {
              const c = diverging(e.ret, scale)
              return (
                <div key={e.ticker} className="rounded-lg px-3 py-2" style={{ background: c.bg, color: c.fg }}
                     title={`${e.ticker} · ${e.label}`}>
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-sm font-semibold">{e.ticker}</span>
                    <span className="tnum text-sm font-semibold">{ret(e.ret)}</span>
                  </div>
                  <div className="truncate text-[11px] opacity-80">{e.label}</div>
                </div>
              )
            })}
          </div>
        </div>
      ))}
    </div>
  )
}

const PERIOD_LABELS: Record<string, string> = { LIVE: 'Today, live', '1D': 'Last close', '5D': '5 days', '10D': '10 days', '1M': '1 month', '3M': '3 months', '6M': '6 months', YTD: 'YTD', '1Y': '1 year' }
const ORDER = ['1D', '5D', '10D', '1M', '3M', '6M', 'YTD', '1Y', 'LY']
const longDay = (d: string) => new Date(d + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })

const LIVE = 'LIVE'
const time = (iso: string) => new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', second: '2-digit', timeZoneName: 'short' })

function LiveNote({ live, day, loading }: { live: MarketLive; day: string; loading: boolean }) {
  if (!live.on) return <p className="text-sm text-gray-600">{live.why}, so this shows the close of {longDay(day)}.{live.why?.includes('login') && ' Renew the Schwab login to get live prices back.'}</p>
  const what = live.phase === 'before' ? 'Before the open. Few shares trade now, so small stocks can show odd moves.' : live.phase === 'after' ? 'Closing prices of the regular session.' : 'Live prices, updated every minute.'
  return (
    <p className="flex flex-wrap items-center gap-x-2 text-sm text-gray-600" aria-live="polite">
      {live.phase === 'open' && <span className="h-2 w-2 rounded-full bg-emerald-500" aria-hidden />}
      <span>{what}</span>
      <span className="tnum text-gray-500">{live.read_at && time(live.read_at)}, {live.traded?.toLocaleString()} of {live.members?.toLocaleString()} stocks traded today{loading ? ', updating' : ''}</span>
    </p>
  )
}

function DayView({ fund }: { fund: string }) {
  const [pick, setPick] = useState<{ period?: string; start?: string; end?: string }>({ period: LIVE })
  const live = pick.period === LIVE
  const { data: day, loading, error, reload } = useAsync(() => (live ? api.marketLive(fund) : api.marketWindow({ ...pick, fund })), [fund, pick.period, pick.start, pick.end])
  useEffect(() => {
    if (!live) return
    const id = setInterval(() => { if (!document.hidden) reload() }, 60_000)
    return () => clearInterval(id)
  }, [live, reload])

  if (!day) return error ? <ErrorBanner message={error} /> : loading ? <Spinner /> : null

  const i = day.dates.indexOf(day.date), one = day.days === 1, oldest = day.dates[0], newest = day.dates[day.dates.length - 1]
  const rsp = day.groups.flatMap((g) => g.etfs).find((e) => e.ticker === 'RSP')
  const sumSectors = day.sectors.reduce((a, s) => a + s.contrib, 0)
  const gap = day.residual != null && Math.abs(day.residual) >= 0.01
  const when = one ? longDay(day.date) : `${longDay(day.start)} to ${longDay(day.date)}`
  const go = (n: number) => setPick({ start: day.dates[n], end: day.dates[n] })
  const range = (start: string, end: string) => { if (start && end) setPick(start <= end ? { start, end } : { start: end, end: start }) }
  const field = 'rounded-md border border-gray-200 bg-white px-2 py-1 text-sm text-gray-700'

  return (
    <section className="space-y-5">
      <div className="space-y-3">
        <h2 className="text-lg font-semibold text-gray-900">Choose a period</h2>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="flex flex-wrap rounded-lg border border-gray-200 bg-white p-0.5" role="group" aria-label="Period">
            {[LIVE, ...ORDER.filter((p) => day.periods.includes(p))].map((p) => (
              <button key={p} type="button" aria-pressed={pick.period === p} onClick={() => setPick({ period: p })}
                      className={`rounded-md px-3 py-1 text-sm ${pick.period === p ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>
                {PERIOD_LABELS[p] ?? String(Number(newest.slice(0, 4)) - 1)}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2 text-sm text-gray-600">
            <label className="flex items-center gap-1.5">From <input type="date" className={field} min={oldest} max={newest} value={day.start} onChange={(e) => range(e.target.value, day.date)} /></label>
            <label className="flex items-center gap-1.5">to <input type="date" className={field} min={oldest} max={newest} value={day.date} onChange={(e) => range(day.start, e.target.value)} /></label>
          </div>
          {one && !live && (
            <div className="flex items-center gap-2">
              <button type="button" className={`${field} disabled:opacity-40`} disabled={i <= 0} onClick={() => go(i - 1)}>← Day before</button>
              <button type="button" className={`${field} disabled:opacity-40`} disabled={i >= day.dates.length - 1} onClick={() => go(i + 1)}>Day after →</button>
            </div>
          )}
        </div>
        {error && <ErrorBanner message={error} />}
        {live && day.live && <LiveNote live={day.live} day={day.date} loading={loading} />}
      </div>

      {gap && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
          The parts below miss {fund}'s return by {Math.abs(day.residual! * 100).toFixed(1)} points, because its members changed during this period. Trust the order of the lists more than the exact contributions. Each stock's own return is not affected.
        </p>
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label={`${day.index} (${fund})`} value={ret(day.spy_ret)} tone={(day.spy_ret ?? 0) >= 0 ? 'good' : 'bad'} sub={when} />
        {fund === 'SPY' ? (
          <Stat label="Equal-weight (RSP)" value={ret(rsp?.ret)}
                sub={rsp?.ret != null && day.spy_ret != null
                  ? (rsp.ret > day.spy_ret ? 'Broad market beat the giants' : 'Giants beat the broad market')
                  : undefined} />
        ) : <Stat label="Middle stock" value={ret(day.median_ret)} sub="Half of today's members did better, half worse" />}
        <Stat label="Top 10 stocks added" value={pts(day.top_share)} sub={`${day.up} stocks helped, ${day.down} hurt`} />
        <Stat label="Explained by sectors" value={pts(day.sectors.length ? sumSectors : null)}
              tone={gap ? 'bad' : undefined} sub={day.residual != null ? `unexplained ${pts(day.residual)}` : 'no holdings snapshot'} />
      </div>

      <div className="space-y-4">
        <Card className="p-5">
          <div className="mb-1 text-sm font-semibold text-gray-900">Contribution by sector</div>
          <div className="mb-3 text-xs text-gray-500">
            Percentage points of {fund}'s return{live && day.live?.on ? '' : ', dividends included'}.{one ? '' : ' Daily contributions, compounded, so they add up to the whole move, apart from the unexplained part above.'}
          </div>
          {day.sectors.length ? <SectorBars day={day} fund={fund} /> : <Empty message="No holdings snapshot yet" />}
        </Card>
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <MoversTable title={`Pushed ${fund} up`} rows={day.leaders} />
          <MoversTable title={`Pulled ${fund} down`} rows={day.laggards} />
        </div>
        <div>
          <h3 className="text-base font-semibold text-gray-900">Best and worst performers in the {day.index}</h3>
          <p className="text-xs text-gray-500">The {day.best.length} best and {day.worst.length} worst by the stock's own return, whatever its size. A small company can top this list and barely move {fund}.</p>
        </div>
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <MoversTable title={`Top ${day.best.length}`} rows={day.best} />
          <MoversTable title={`Worst ${day.worst.length}`} rows={day.worst} />
        </div>
      </div>
      {day.weights_since && day.start < day.weights_since && (
        <p className="text-xs text-gray-500">We save {fund}'s holdings every week since {longDay(day.weights_since)}. Weights before that are worked back from the members on that day, so stocks that left the index earlier are missing. Weight is the average over the period.</p>
      )}

      <Card className="p-5">
        <div className="mb-3 text-sm font-semibold text-gray-900">ETF returns, {when}</div>
        <EtfGroups day={day} scale={one ? 0.03 : Math.max(0.03, 0.03 * Math.sqrt(day.days))} />
      </Card>
    </section>
  )
}

// ---- persistence view -------------------------------------------------------------

const WINDOW_LABELS: Record<string, string> = { '1D': '1 day', '3D': '3 days', '5D': '5 days', '10D': '2 wks', '3W': '3 wks', '1M': '1 mo', '2M': '2 mo', '3M': '3 mo', '6M': '6 mo', YTD: 'YTD', '1Y': '1 yr', '2Y': '2 yrs' }
const KINDS: LastingKind[] = ['steady', 'turned', 'new']
const KIND_TEXT: Record<'up' | 'down', Record<LastingKind, [string, string]>> = {
  up: { steady: ['Steady', 'pushed it up over the long and the short windows'], turned: ['Turned down', 'pushed it up for months, but pulled it down over the last 5 days and 2 weeks'], new: ['New', 'pushing it up mainly in the last days'] },
  down: { steady: ['Steady', 'pulled it down over the long and the short windows'], turned: ['Turned up', 'pulled it down for months, but pushed it up over the last 5 days and 2 weeks'], new: ['New', 'pulling it down mainly in the last days'] },
}

const RETURN_TEXT: typeof KIND_TEXT = {
  up: { steady: ['Steady', 'among the best over the long and the short windows'], turned: ['Turned down', 'among the best for months, but down over the last 5 days and 2 weeks'], new: ['New', 'among the best mainly in the last days'] },
  down: { steady: ['Steady', 'among the worst over the long and the short windows'], turned: ['Turned up', 'among the worst for months, but up over the last 5 days and 2 weeks'], new: ['New', 'among the worst mainly in the last days'] },
}

function LastingTable({ d, side, show }: { d: MarketPersistence; side: 'up' | 'down'; show: 'size' | 'days' }) {
  const text = (d.by === 'impact' ? KIND_TEXT : RETURN_TEXT)[side], rows = d[side], unit = d.by === 'impact' ? 'points' : 'return'
  const scale = d.windows.map((_, i) => Math.max(1e-6, ...[...d.up, ...d.down].map((r) => Math.abs(r.cells[i].v ?? 0))))
  const size = (v: number | null) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(d.by === 'impact' ? 2 : 0)}${d.by === 'impact' ? '' : '%'}`)
  const cell = (r: LastingRow, i: number) => {
    const c = r.cells[i], days = c.days == null ? '—' : `${Math.round(c.days * 100)}%`, n = d.windows[i].days
    const col = show === 'size' ? diverging(c.v, scale[i]) : diverging(c.days == null || n === 1 ? null : (side === 'up' ? 1 : -1) * (c.days - 0.5), 0.3)
    return (
      <td key={d.windows[i].key} className="px-0.5 py-1 text-right">
        <span className={`inline-block w-full min-w-11 rounded px-1 py-0.5 ${c.top ? 'font-semibold' : ''}`} style={{ background: col.bg, color: col.fg }}
              title={`${r.ticker}, ${WINDOW_LABELS[d.windows[i].key]}: ${size(c.v)} ${unit}, ${days} of ${n} days${c.top ? `, among the ${d.top} strongest` : ''}`}>
          {show === 'size' ? size(c.v) : days}
        </span>
      </td>
    )
  }
  return (
    <Card className="overflow-x-auto p-5">
      <h3 className="text-sm font-semibold text-gray-900">{d.by === 'impact' ? (side === 'up' ? `Kept pushing ${d.fund} up` : `Kept pulling ${d.fund} down`) : side === 'up' ? 'Kept rising the most' : 'Kept falling the most'}</h3>
      {rows.length === 0 ? <Empty message="No stock did this consistently" /> : (
        <table className="tnum mt-3 w-full min-w-[960px] text-xs">
          <thead>
            <tr className="text-gray-500">
              <th className="pb-2 text-left font-medium">Stock</th>
              <th className="px-1 pb-2 text-right font-medium" title={`Windows in which it was among the ${d.top} strongest`}>Windows</th>
              {d.live.on && <th className="px-1 pb-2 text-right font-medium">Today</th>}
              {d.windows.map((w) => <th key={w.key} className="px-1 pb-2 text-right font-medium">{WINDOW_LABELS[w.key]}</th>)}
            </tr>
            <tr className="border-t border-gray-100 text-gray-500">
              <td className="py-1.5">{d.fund} itself</td><td />
              {d.live.on && <td className="px-1 text-right">{ret(d.live.fund, 1)}</td>}
              {d.windows.map((w) => <td key={w.key} className="px-1 text-right">{ret(w.ret, 1)}</td>)}
            </tr>
          </thead>
          <tbody>
            {KINDS.filter((k) => rows.some((r) => r.kind === k)).map((k) => (
              <Fragment key={k}>
                <tr><td colSpan={d.windows.length + 3} className="pb-1 pt-4 text-gray-500"><span className="font-semibold text-gray-900">{text[k][0]}</span>: {text[k][1]}</td></tr>
                {rows.filter((r) => r.kind === k).map((r) => (
                  <tr key={r.ticker} className="border-t border-gray-50">
                    <td className="max-w-40 truncate py-1 pr-2" title={`${r.name}, ${r.sector}`}>
                      <Link to={`/research?ticker=${r.ticker}`} className="text-sm font-semibold text-gray-900 hover:text-indigo-700">{r.ticker}</Link> <span className="text-gray-500">{r.name}</span>
                    </td>
                    <td className="px-1 text-right text-gray-700">{r.count} of {d.windows.length}</td>
                    {d.live.on && <td className={`px-1 text-right font-medium ${(r.today ?? 0) >= 0 ? 'text-blue-700' : 'text-red-700'}`}>{r.today == null ? '—' : d.by === 'impact' ? size(r.today) : ret(r.today, 1)}</td>}
                    {d.windows.map((_, i) => cell(r, i))}
                  </tr>
                ))}
              </Fragment>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}

function PersistenceView({ fund, index }: { fund: string; index: string }) {
  const [by, setBy] = useState<'impact' | 'return'>('impact')
  const [show, setShow] = useState<'size' | 'days'>('size')
  const { data: d, loading, error, reload } = useAsync(() => api.marketPersistence(fund, by), [fund, by])
  useEffect(() => {
    const id = setInterval(() => { if (!document.hidden) reload() }, 60_000)
    return () => clearInterval(id)
  }, [reload])
  const pick = (on: boolean) => `rounded-md px-3 py-1 text-sm ${on ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`
  const box = 'flex rounded-lg border border-gray-200 bg-white p-0.5'
  return (
    <section id="persistence" className="scroll-mt-6 space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-gray-900">Names that keep moving the {index}</h2>
        <p className="mt-1 max-w-3xl text-sm text-gray-600">
          Stocks that were among the {d?.top ?? 30} strongest on the same side in window after window, from 1 day to 2 years. A dark cell is a big push; bold means it made the top {d?.top ?? 30} in that window.
        </p>
      </div>
      <div className="flex flex-wrap gap-3">
        <div className={box} role="group" aria-label="Rank by">
          <button type="button" aria-pressed={by === 'impact'} className={pick(by === 'impact')} onClick={() => setBy('impact')}>By effect on {fund}</button>
          <button type="button" aria-pressed={by === 'return'} className={pick(by === 'return')} onClick={() => setBy('return')}>By own return, any size</button>
        </div>
        <div className={box} role="group" aria-label="Show">
          <button type="button" aria-pressed={show === 'size'} className={pick(show === 'size')} onClick={() => setShow('size')}>{by === 'impact' ? 'Points' : 'Return'}</button>
          <button type="button" aria-pressed={show === 'days'} className={pick(show === 'days')} onClick={() => setShow('days')}>Share of days</button>
        </div>
      </div>
      {error && <ErrorBanner message={error} />}
      {!d && loading && <Spinner />}
      {d && (
        <>
          <LastingTable d={d} side="up" show={show} />
          <LastingTable d={d} side="down" show={show} />
          <p className="max-w-3xl text-xs text-gray-500">
            Windows end at the close of {longDay(d.as_of)}{d.live.on ? '; Today is live and not part of them' : ''}. {show === 'days' ? (by === 'impact' ? 'Share of days: how often the stock pushed that way.' : `Share of days: how often it did better (or worse) than ${d.fund}.`) : by === 'impact' ? `Points are percentage points of ${d.fund}'s return.` : "Return is the stock's own."} 2 weeks is 10 trading days.
            {d.weights_since && ` We save the members every week since ${longDay(d.weights_since)}, so for earlier dates stocks that have left the index are missing.`}
          </p>
          <p className="max-w-3xl text-xs text-gray-500">
            This shows who is driving the index; it is not a buy or short signal by itself. Tested on today's S&amp;P 500 members since 2014: ranked by effect, these names did no better or worse than the average member over the next 5 or 10 days. Ranked by own return, the steady winners did 0.4% better over 5 days, but so did the steady losers, so shorting a steady loser has not paid.
          </p>
        </>
      )}
    </section>
  )
}

// ---- trend view ------------------------------------------------------------------

function foldSectors(t: MarketTrend) {
  const named = t.sectors.filter((s) => s in SECTOR_COLORS)
  const rest = t.sectors.filter((s) => !(s in SECTOR_COLORS))
  const keys = [...Object.keys(SECTOR_COLORS).filter((s) => named.includes(s)), ...(rest.length ? [OTHER] : [])]
  const data = t.series.map((p) => {
    const row: Record<string, number | string> = { date: p.date, [FUND_LINE]: (p.spy as number) * 100 }
    for (const s of named) row[s] = (p[s] as number) * 100
    if (rest.length) row[OTHER] = rest.reduce((a, s) => a + (p[s] as number), 0) * 100
    return row
  })
  return { keys, data, rest }
}

function TrendView({ fund, index }: { fund: string; index: string }) {
  const [months, setMonths] = useState(6)
  const { data: t, loading, error } = useAsync(() => api.marketTrend(months, fund), [months, fund])
  const folded = useMemo(() => (t ? foldSectors(t) : null), [t])

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-gray-900">Which sectors drove the {index}</h2>
        <div className="ml-auto flex rounded-lg border border-gray-200 bg-white p-0.5">
          {[3, 6, 12].map((m) => (
            <button key={m} onClick={() => setMonths(m)}
                    className={`rounded-md px-3 py-1 text-sm ${m === months ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600'}`}>
              {m} months
            </button>
          ))}
        </div>
      </div>

      {error && <ErrorBanner message={error} />}
      {!t && loading && <Spinner />}
      {t && folded && (
        <>
          <Card className="p-5">
            <div className="mb-1 text-sm font-semibold text-gray-900">
              Cumulative contribution to {fund}, {t.start} → {t.end}
            </div>
            <div className="mb-3 text-xs text-gray-500">
              Running total of each sector's daily contribution, in percentage points. {fund}'s own return
              (dashed) for reference: {fund} {ret(t.spy_total)} over the window.
              {folded.rest.length > 0 && ` "${OTHER}" = ${folded.rest.join(', ')}.`}
            </div>
            {folded.data.length === 0 ? <Empty message="No data in this window" /> : (
              <ResponsiveContainer width="100%" height={340}>
                <LineChart data={folded.data} margin={{ left: 0, right: 16, top: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#9ca3af' }} minTickGap={48} />
                  <YAxis tick={{ fontSize: 11, fill: '#9ca3af' }} width={44}
                         tickFormatter={(v) => `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(0)}`} />
                  <ReferenceLine y={0} stroke="#d1d5db" />
                  <Tooltip
                    formatter={(v, name) => [`${Number(v) >= 0 ? '+' : ''}${Number(v).toFixed(2)}${name === FUND_LINE ? '%' : ' pts'}`, name]}
                    itemSorter={(item) => -Number(item.value)}
                    contentStyle={{ fontSize: 12, borderRadius: 8 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line dataKey={FUND_LINE} stroke="#111827" strokeWidth={2} strokeDasharray="5 4" dot={false} />
                  {folded.keys.map((k) => (
                    <Line key={k} dataKey={k} stroke={SECTOR_COLORS[k] ?? OTHER_COLOR} strokeWidth={2} dot={false} />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            )}
          </Card>

          <Card className="overflow-x-auto p-5">
            <div className="mb-1 text-sm font-semibold text-gray-900">By month</div>
            <div className="mb-3 text-xs text-gray-500">
              Each sector's contribution to {fund} in percentage points. "Other" is the rest of {fund}'s
              return: compounding, and the few holdings we can't price.
            </div>
            <table className="tnum w-full text-sm">
              <thead>
                <tr className="text-xs text-gray-400">
                  <th className="pb-2 text-left font-medium">Sector</th>
                  {t.monthly.map((m) => <th key={m.month} className="pb-2 text-right font-medium">{m.month}</th>)}
                  <th className="pb-2 text-right font-medium">Total</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-t border-gray-100 font-semibold">
                  <td className="py-1.5 text-gray-900">{fund} return</td>
                  {t.monthly.map((m) => <td key={m.month} className="py-1.5 text-right">{ret(m.spy_ret, 1)}</td>)}
                  <td className="py-1.5 text-right">{ret(t.spy_total, 1)}</td>
                </tr>
                {t.sectors.map((s) => (
                  <tr key={s} className="border-t border-gray-50">
                    <td className="py-1 text-gray-700">
                      {s} <span className="text-xs text-gray-400">{t.sector_etfs[s] ?? ''}</span>
                    </td>
                    {t.monthly.map((m) => {
                      const v = m.sectors[s] ?? 0
                      const c = diverging(v, 0.02)
                      return (
                        <td key={m.month} className="px-1 py-1 text-right">
                          <span className="inline-block min-w-14 rounded px-1.5 py-0.5"
                                style={{ background: c.bg, color: c.fg }}>
                            {(v * 100 >= 0 ? '+' : '') + (v * 100).toFixed(2)}
                          </span>
                        </td>
                      )
                    })}
                    <td className="py-1 text-right font-medium text-gray-900">{pts(t.totals[s])}</td>
                  </tr>
                ))}
                <tr className="border-t border-gray-100 text-gray-500">
                  <td className="py-1.5">Other</td>
                  {t.monthly.map((m) => <td key={m.month} className="py-1.5 text-right">{(m.other * 100 >= 0 ? '+' : '') + (m.other * 100).toFixed(2)}</td>)}
                  <td />
                </tr>
              </tbody>
            </table>
          </Card>
        </>
      )}
    </section>
  )
}

// ---- page -------------------------------------------------------------------------

const FUNDS: [string, string][] = [['SPY', 'S&P 500'], ['QQQ', 'Nasdaq 100'], ['ONEQ', 'Nasdaq Composite'], ['OEF', 'S&P 100'], ['DIA', 'Dow 30'], ['MDY', 'S&P MidCap 400'], ['IWM', 'Russell 2000']]

export default function Spy() {
  const [params, setParams] = useSearchParams()
  const [fund, index] = FUNDS.find(([f]) => f === params.get('index')) ?? FUNDS[0]
  return (
    <div className="space-y-8">
      <PageHeader title="What moved the indexes"
                  subtitle="The sectors and stocks behind each index's move, and its best and worst performers, over any period." />
      <div className="flex flex-wrap gap-2" role="group" aria-label="Index">
        {FUNDS.map(([f, name]) => (
          <button key={f} type="button" aria-pressed={f === fund} onClick={() => setParams({ index: f }, { replace: true })}
                  className={`rounded-lg border px-3 py-1.5 text-left text-sm ${f === fund ? 'border-indigo-300 bg-indigo-50 text-indigo-700' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'}`}>
            <span className="font-semibold">{f}</span> <span className="text-xs opacity-80">{name}</span>
          </button>
        ))}
      </div>
      <nav className="-mt-4 flex flex-wrap gap-x-4 text-sm" aria-label="On this page">
        <a href="#persistence" className="text-indigo-700 hover:underline">Names that keep moving the {index} ↓</a>
        <a href="#sectors" className="text-indigo-700 hover:underline">Sectors over time ↓</a>
      </nav>
      <DayView fund={fund} />
      <PersistenceView fund={fund} index={index} />
      <div id="sectors" className="scroll-mt-6"><TrendView fund={fund} index={index} /></div>
    </div>
  )
}
