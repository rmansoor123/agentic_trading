import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api, type MarketDay, type MarketKeeps, type MarketLive, type MarketMover, type MarketTrend } from '../lib/api'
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

// ---- what keeps moving it ---------------------------------------------------------

const WINDOW_LABELS: Record<string, string> = { '1D': '1 day', '3D': '3 days', '5D': '5 days', '10D': '2 weeks', '3W': '3 weeks', '1M': '1 month', '2M': '2 months', '3M': '3 months', '6M': '6 months', YTD: 'YTD', '1Y': '1 year', '2Y': '2 years' }
const list = (x: string[]) => (x.length < 2 ? x.join('') : `${x.slice(0, -1).join(', ')} and ${x[x.length - 1]}`)

function Strip({ values, unit }: { values: (number | null)[]; unit: string }) {
  const top = Math.max(1e-9, ...values.map((v) => Math.abs(v ?? 0))), w = 150 / values.length
  return (
    <svg viewBox="0 0 150 30" className="h-[30px] w-[150px]" preserveAspectRatio="none" role="img" aria-label={`Points ${unit} by ${unit}, oldest first`}>
      <line x1="0" x2="150" y1="15" y2="15" stroke="#d1d5db" strokeWidth="0.5" />
      {values.map((v, i) => {
        const h = Math.max(1, (Math.abs(v ?? 0) / top) * 14)
        return v == null ? null : <rect key={i} x={i * w + w * 0.12} width={Math.min(w * 0.76, 16)} y={v >= 0 ? 15 - h : 15} height={h} fill={barColor(v)} />
      })}
    </svg>
  )
}

function KeepsList({ d, kind, side }: { d: MarketKeeps; kind: 'industries' | 'stocks'; side: 'up' | 'down' }) {
  const rows = d[kind][side]
  return (
    <Card className="overflow-x-auto p-5">
      <h4 className="flex items-center gap-2 text-sm font-semibold text-gray-900"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: barColor(side === 'up' ? 1 : -1) }} aria-hidden />{side === 'up' ? `Kept lifting ${d.fund}` : `Kept dragging ${d.fund}`}</h4>
      {rows.length === 0 ? <p className="mt-3 text-sm text-gray-600">Nothing {side === 'up' ? 'lifted' : 'dragged'} it on most {d.unit}s of this period.</p> : (
        <ul className="mt-2 divide-y divide-gray-100">
          {rows.map((r) => (
            <li key={r.key} className="tnum flex items-center gap-4 py-2.5">
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm">
                  {kind === 'stocks' ? <><Link to={`/research?ticker=${r.key}`} className="font-semibold text-gray-900 hover:text-indigo-700">{r.key}</Link> <span className="text-gray-500">{r.name}</span></>
                    : <span className="font-semibold text-gray-900">{r.key}</span>}
                </div>
                <div className="text-xs text-gray-600">
                  {side === 'up' ? 'Helped' : 'Hurt'} on {r.hits} of {r.bars} {d.unit}{r.bars === 1 ? '' : 's'}{kind === 'industries' && r.names?.length ? `, mostly ${list(r.names)}` : ''}
                </div>
                {r.also.length > 0 && <div className="text-xs text-gray-500" title={`Also over ${list(r.also.map((w) => WINDOW_LABELS[w]))}`}>Same way in {r.also.length} other period{r.also.length === 1 ? '' : 's'}</div>}
              </div>
              <div className="hidden shrink-0 sm:block"><Strip values={r.strip} unit={d.unit} /></div>
              <div className="w-20 shrink-0 text-right">
                <div className="text-sm font-semibold text-gray-900">{pts(r.points)}</div>
                {r.today != null ? <div className={`text-xs ${r.today >= 0 ? 'text-blue-700' : 'text-red-700'}`}>today {ret(r.today, 1)}</div> : r.ret != null && <div className="text-xs text-gray-500">stock {ret(r.ret, 1)}</div>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function Answer({ d }: { d: MarketKeeps }) {
  const names = (kind: 'industries' | 'stocks', side: 'up' | 'down', n: number) => list(d[kind][side].slice(0, n).map((r) => (kind === 'stocks' ? r.name?.replace(/,? (Inc|Corp|Corporation|Co|Company|Ltd|plc|Holdings|Technologies)\b.*$/i, '') || r.key : r.key)))
  const line = (side: 'up' | 'down') => {
    const s = names('stocks', side, 3), g = names('industries', side, 2)
    if (!s && !g) return <>Nothing {side === 'up' ? 'lifted' : 'dragged'} it on most {d.unit}s.</>
    return <><strong className="font-semibold">{s || g}</strong> kept {side === 'up' ? 'lifting' : 'dragging'} it{s && g ? <>; by industry, {g}</> : null}.</>
  }
  return (
    <Card className="p-5">
      <p className="text-base leading-relaxed text-gray-900">
        Over {d.period === '1D' ? 'the last day' : d.period === 'YTD' ? 'the year so far' : `the last ${WINDOW_LABELS[d.period].replace(/^1 /, '')}`} the {d.index} is <strong className="font-semibold">{d.ret >= 0 ? 'up' : 'down'} {Math.abs(d.ret * 100).toFixed(1)}%</strong>{d.days > 1 ? `, rising on ${d.up_days} of ${d.days} days` : ''}.
      </p>
      <p className="mt-2 text-sm leading-relaxed text-gray-700">{line('up')}</p>
      <p className="mt-1 text-sm leading-relaxed text-gray-700">{line('down')}</p>
      {d.stocks.jumpy.length > 0 && d.days > 1 && (
        <p className="mt-3 border-t border-gray-100 pt-3 text-xs text-gray-600">Big, but not steady: {d.stocks.jumpy.map((r) => `${r.key} ${pts(r.points)}, ${r.points >= 0 ? 'helped' : 'hurt'} on ${r.hits} of ${r.bars}`).join('; ')}. A few big {d.unit}s made these totals.</p>
      )}
    </Card>
  )
}

function KeepsView({ fund }: { fund: string }) {
  const [period, setPeriod] = useState('1M')
  const { data: d, loading, error, reload } = useAsync(() => api.marketKeeps(fund, period), [fund, period])
  useEffect(() => {
    const id = setInterval(() => { if (!document.hidden) reload() }, 60_000)
    return () => clearInterval(id)
  }, [reload])
  if (!d) return error ? <ErrorBanner message={error} /> : loading ? <Spinner /> : null
  return (
    <section className={`space-y-5 ${loading ? 'opacity-70' : ''}`}>
      <div className="flex w-fit flex-wrap rounded-lg border border-gray-200 bg-white p-0.5" role="group" aria-label="Period">
        {d.periods.map((p) => (
          <button key={p} type="button" aria-pressed={period === p} onClick={() => setPeriod(p)}
                  className={`rounded-md px-3 py-1 text-sm ${period === p ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{WINDOW_LABELS[p]}</button>
        ))}
      </div>
      {error && <ErrorBanner message={error} />}
      <Answer d={d} />
      {(['industries', 'stocks'] as const).map((kind) => (
        <div key={kind} className="space-y-3">
          <h3 className="text-base font-semibold text-gray-900">{kind === 'industries' ? 'Industries' : 'Stocks'}</h3>
          <div className="grid items-start gap-4 xl:grid-cols-2"><KeepsList d={d} kind={kind} side="up" /><KeepsList d={d} kind={kind} side="down" /></div>
        </div>
      ))}
      <div className="max-w-3xl space-y-2 text-xs text-gray-500">
        <p>Steady means it moved {fund} the same way on at least 55% of the {d.unit}s, so one big {d.unit} is not enough. Lists are ordered by total points of {fund}'s return, {longDay(d.start)} to {longDay(d.as_of)}. Each bar is one {d.unit}: blue helped, red hurt.{d.live.on ? ' "Today" is the live move and is not counted yet.' : ''}</p>
        <p>This explains the market; it does not predict it. Since 2014, stocks that had kept lifting or dragging the S&amp;P 500 did no better or worse than the average member over the next 5 or 10 days.</p>
      </div>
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

const TABS: [string, string][] = [['now', 'What moved it'], ['keeps', 'What keeps moving it'], ['sectors', 'Sectors over time']]

export default function Spy() {
  const [params, setParams] = useSearchParams()
  const [fund, index] = FUNDS.find(([f]) => f === params.get('index')) ?? FUNDS[0]
  const { hash } = useLocation()                     // #persistence: the address given before this view had a tab
  const view = TABS.find(([v]) => v === params.get('view'))?.[0] ?? (hash === '#persistence' && !params.has('index') ? 'keeps' : 'now')
  return (
    <div className="space-y-8">
      <PageHeader title="What moved the indexes"
                  subtitle="The sectors and stocks behind each index's move, and its best and worst performers, over any period." />
      <div className="flex flex-wrap gap-2" role="group" aria-label="Index">
        {FUNDS.map(([f, name]) => (
          <button key={f} type="button" aria-pressed={f === fund} onClick={() => setParams({ index: f, ...(view === 'now' ? {} : { view }) }, { replace: true })}
                  className={`rounded-lg border px-3 py-1.5 text-left text-sm ${f === fund ? 'border-indigo-300 bg-indigo-50 text-indigo-700' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'}`}>
            <span className="font-semibold">{f}</span> <span className="text-xs opacity-80">{name}</span>
          </button>
        ))}
      </div>
      <div className="flex gap-6 border-b border-gray-200" role="tablist" aria-label="View">
        {TABS.map(([v, label]) => (
          <button key={v} type="button" role="tab" aria-selected={view === v} onClick={() => setParams({ index: fund, ...(v === 'now' ? {} : { view: v }) }, { replace: true })}
                  className={`-mb-px border-b-2 pb-2 text-sm font-medium ${view === v ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-gray-600 hover:text-gray-900'}`}>{label}</button>
        ))}
      </div>
      {view === 'keeps' ? <KeepsView fund={fund} /> : view === 'sectors' ? <TrendView fund={fund} index={index} /> : <DayView fund={fund} />}
    </div>
  )
}
