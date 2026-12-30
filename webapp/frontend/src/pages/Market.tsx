import MacroPanel from '../components/MacroPanel'
import { useMemo, useState } from 'react'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api, type MarketDay, type MarketHeatmap, type MarketMover, type MarketTrend } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { signedPct } from '../lib/format'
import { Card, PageHeader, Spinner, ErrorBanner, Empty, Stat } from '../components/ui'

// ---- colour ----------------------------------------------------------------
// Diverging: blue = up, red = down, gray midpoint. Colour-blind safe, unlike green/red;
// every value is also printed with its sign, so colour never carries meaning alone.
const UP = [42, 120, 214]       // #2a78d6
const DOWN = [227, 73, 72]      // #e34948
const MID = [240, 239, 236]     // #f0efec

function diverging(v: number | null | undefined, scale: number): { bg: string; fg: string } {
  if (v == null || Number.isNaN(v)) return { bg: '#ffffff', fg: '#9ca3af' }
  const t = Math.min(Math.abs(v) / scale, 1) * 0.9
  const pole = v >= 0 ? UP : DOWN
  const c = MID.map((m, i) => Math.round(m + (pole[i] - m) * t))
  return { bg: `rgb(${c.join(',')})`, fg: t > 0.55 ? '#ffffff' : '#1f2937' }
}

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
const OTHER_COLOR = '#9ca3af'

const pts = (v: number | null | undefined, dp = 2) =>
  v == null ? '—' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(dp)} pts`
const ret = (v: number | null | undefined, dp = 2) => (v == null ? '—' : signedPct(v, dp))

// ---- day view ------------------------------------------------------------------

function SectorBars({ day }: { day: MarketDay }) {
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
                <div className="tnum text-gray-700">Contribution to SPY: {pts(s.contrib)}</div>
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
              <th className="pb-2 text-right font-medium">Weight</th>
              <th className="pb-2 text-right font-medium">Return</th>
              <th className="pb-2 text-right font-medium">Contribution</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.ticker} className="border-t border-gray-50">
                <td className="py-1.5">
                  <span className="font-semibold text-gray-900">{m.ticker}</span>
                  <span className="ml-2 text-xs text-gray-400">{m.name}</span>
                </td>
                <td className="py-1.5 text-right text-gray-500">{(m.weight * 100).toFixed(2)}%</td>
                <td className="py-1.5 text-right text-gray-700">{ret(m.ret)}</td>
                <td className="py-1.5 text-right font-medium text-gray-900">{pts(m.contrib)}</td>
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

const PERIOD_LABELS: Record<string, string> = { '1D': '1 day', '5D': '5 days', '10D': '10 days', '1M': '1 month', '3M': '3 months', '6M': '6 months', YTD: 'YTD', '1Y': '1 year' }
const ORDER = ['1D', '5D', '10D', '1M', '3M', '6M', 'YTD', '1Y', 'LY']
const longDay = (d: string) => new Date(d + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })

function DayView() {
  const [pick, setPick] = useState<{ period?: string; start?: string; end?: string }>({ period: '1D' })
  const { data: day, loading, error } = useAsync(() => api.marketWindow(pick), [pick.period, pick.start, pick.end])

  if (!day) return error ? <ErrorBanner message={error} /> : loading ? <Spinner /> : null

  const i = day.dates.indexOf(day.date), one = day.days === 1, oldest = day.dates[0], newest = day.dates[day.dates.length - 1]
  const rsp = day.groups.flatMap((g) => g.etfs).find((e) => e.ticker === 'RSP')
  const sumSectors = day.sectors.reduce((a, s) => a + s.contrib, 0)
  const when = one ? longDay(day.date) : `${longDay(day.start)} to ${longDay(day.date)}`
  const go = (n: number) => setPick({ start: day.dates[n], end: day.dates[n] })
  const range = (start: string, end: string) => { if (start && end) setPick(start <= end ? { start, end } : { start: end, end: start }) }
  const field = 'rounded-md border border-gray-200 bg-white px-2 py-1 text-sm text-gray-700'

  return (
    <section id="spy" className="scroll-mt-6 space-y-5">
      <div className="space-y-3">
        <h2 className="text-lg font-semibold text-gray-900">What moved SPY</h2>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="flex flex-wrap rounded-lg border border-gray-200 bg-white p-0.5" role="group" aria-label="Period">
            {ORDER.filter((p) => day.periods.includes(p)).map((p) => (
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
          {one && (
            <div className="flex items-center gap-2">
              <button type="button" className={`${field} disabled:opacity-40`} disabled={i <= 0} onClick={() => go(i - 1)}>← Day before</button>
              <button type="button" className={`${field} disabled:opacity-40`} disabled={i >= day.dates.length - 1} onClick={() => go(i + 1)}>Day after →</button>
            </div>
          )}
        </div>
        {error && <ErrorBanner message={error} />}
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="SPY" value={ret(day.spy_ret)} tone={(day.spy_ret ?? 0) >= 0 ? 'good' : 'bad'} sub={when} />
        <Stat label="Equal-weight (RSP)" value={ret(rsp?.ret)}
              sub={rsp?.ret != null && day.spy_ret != null
                ? (rsp.ret > day.spy_ret ? 'Broad market beat the giants' : 'Giants beat the broad market')
                : undefined} />
        <Stat label="Top 10 stocks added" value={pts(day.top_share)} sub={`${day.up} stocks helped, ${day.down} hurt`} />
        <Stat label="Explained by sectors" value={pts(day.sectors.length ? sumSectors : null)}
              sub={day.residual != null ? `unexplained ${pts(day.residual)}` : 'no holdings snapshot'} />
      </div>

      <div className="space-y-4">
        <Card className="p-5">
          <div className="mb-1 text-sm font-semibold text-gray-900">Contribution by sector</div>
          <div className="mb-3 text-xs text-gray-500">
            Percentage points of SPY's return, dividends included.{one ? '' : ' Daily contributions, compounded, so they add up to the whole move, apart from the unexplained part above.'}
          </div>
          {day.sectors.length ? <SectorBars day={day} /> : <Empty message="No SPY holdings snapshot yet" />}
        </Card>
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <MoversTable title="Pushed SPY up" rows={day.leaders} />
          <MoversTable title="Pulled SPY down" rows={day.laggards} />
        </div>
        <div>
          <h3 className="text-base font-semibold text-gray-900">Best and worst performers in SPY</h3>
          <p className="text-xs text-gray-500">Ranked by the stock's own return, whatever its size. A small company can top this list and barely move SPY.</p>
        </div>
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <MoversTable title="Top performers" rows={day.best} />
          <MoversTable title="Worst performers" rows={day.worst} />
        </div>
      </div>
      {day.start < '2026-12-05' && <p className="text-xs text-gray-500">Weights before December 5, 2026 are estimated from the index's members on that day, so stocks that left the index earlier are missing. Weight is the average over the period.</p>}

      <Card className="p-5">
        <div className="mb-3 text-sm font-semibold text-gray-900">ETF returns, {when}</div>
        <EtfGroups day={day} scale={one ? 0.03 : Math.max(0.03, 0.03 * Math.sqrt(day.days))} />
      </Card>
    </section>
  )
}

// ---- trend view ------------------------------------------------------------------

function foldSectors(t: MarketTrend) {
  const named = t.sectors.filter((s) => s in SECTOR_COLORS)
  const rest = t.sectors.filter((s) => !(s in SECTOR_COLORS))
  const keys = [...Object.keys(SECTOR_COLORS).filter((s) => named.includes(s)), ...(rest.length ? [OTHER] : [])]
  const data = t.series.map((p) => {
    const row: Record<string, number | string> = { date: p.date, SPY: (p.spy as number) * 100 }
    for (const s of named) row[s] = (p[s] as number) * 100
    if (rest.length) row[OTHER] = rest.reduce((a, s) => a + (p[s] as number), 0) * 100
    return row
  })
  return { keys, data, rest }
}

function TrendView() {
  const [months, setMonths] = useState(6)
  const { data: t, loading, error } = useAsync(() => api.marketTrend(months), [months])
  const folded = useMemo(() => (t ? foldSectors(t) : null), [t])

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-gray-900">Which sectors drove SPY</h2>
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
              Cumulative contribution to SPY, {t.start} → {t.end}
            </div>
            <div className="mb-3 text-xs text-gray-500">
              Running total of each sector's daily contribution, in percentage points. SPY's own return
              (dashed) for reference: SPY {ret(t.spy_total)} over the window.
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
                    formatter={(v, name) => [`${Number(v) >= 0 ? '+' : ''}${Number(v).toFixed(2)}${name === 'SPY' ? '%' : ' pts'}`, name]}
                    itemSorter={(item) => -Number(item.value)}
                    contentStyle={{ fontSize: 12, borderRadius: 8 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line dataKey="SPY" stroke="#111827" strokeWidth={2} strokeDasharray="5 4" dot={false} />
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
              Each sector's contribution to SPY in percentage points. "Other" is the rest of SPY's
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
                  <td className="py-1.5 text-gray-900">SPY return</td>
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

// ---- heatmap ------------------------------------------------------------------------

function Heatmap() {
  const [days, setDays] = useState(30)
  const { data: h, loading, error } = useAsync(() => api.marketHeatmap(days), [days])
  const [hover, setHover] = useState<{ t: string; label: string; d: string; v: number | null } | null>(null)

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-gray-900">ETF daily returns</h2>
        <div className="ml-auto flex rounded-lg border border-gray-200 bg-white p-0.5">
          {[20, 30, 60].map((d) => (
            <button key={d} onClick={() => setDays(d)}
                    className={`rounded-md px-3 py-1 text-sm ${d === days ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600'}`}>
              {d} days
            </button>
          ))}
        </div>
      </div>
      {error && <ErrorBanner message={error} />}
      {!h && loading && <Spinner />}
      {h && <HeatmapGrid h={h} onHover={setHover} hover={hover} />}
    </section>
  )
}

function HeatmapGrid({ h, hover, onHover }: {
  h: MarketHeatmap
  hover: { t: string; label: string; d: string; v: number | null } | null
  onHover: (x: { t: string; label: string; d: string; v: number | null } | null) => void
}) {
  let lastGroup = ''
  return (
    <Card className="p-5">
      <div className="mb-3 flex flex-wrap items-center gap-4 text-xs text-gray-500">
        <div className="tnum h-5 font-medium text-gray-900">
          {hover ? `${hover.t} · ${hover.label} · ${hover.d}: ${ret(hover.v)}` : 'Hover a cell for the exact return'}
        </div>
        <div className="ml-auto flex items-center gap-1">
          <span>−3%</span>
          {[-0.03, -0.015, 0, 0.015, 0.03].map((v) => (
            <span key={v} className="inline-block h-3 w-6 rounded-sm" style={{ background: diverging(v, 0.03).bg }} />
          ))}
          <span>+3%</span>
        </div>
      </div>
      <div className="overflow-x-auto" onMouseLeave={() => onHover(null)}>
        <table className="border-separate" style={{ borderSpacing: 2 }}>
          <thead>
            <tr>
              <th />
              {h.dates.map((d, i) => (
                <th key={d} className="px-0 text-[10px] font-normal text-gray-400">
                  {i % 5 === 0 || i === h.dates.length - 1 ? d.slice(5) : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {h.rows.map((r) => {
              const header = r.group !== lastGroup
              lastGroup = r.group
              return [
                header && (
                  <tr key={`g-${r.group}`}>
                    <td colSpan={h.dates.length + 1}
                        className="pt-2 text-[11px] font-medium uppercase tracking-wide text-gray-500">{r.group}</td>
                  </tr>
                ),
                <tr key={r.ticker}>
                  <td className="whitespace-nowrap pr-3 text-xs">
                    <span className="font-semibold text-gray-900">{r.ticker}</span>
                    <span className="ml-1.5 text-gray-400">{r.label}</span>
                  </td>
                  {r.rets.map((v, i) => (
                    <td key={h.dates[i]} className="h-5 w-6 min-w-5 cursor-default rounded-sm"
                        style={{ background: diverging(v, 0.03).bg }}
                        onMouseEnter={() => onHover({ t: r.ticker, label: r.label, d: h.dates[i], v })} />
                  ))}
                </tr>,
              ]
            })}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

// ---- page -------------------------------------------------------------------------

export default function Market() {
  return (
    <div className="space-y-10">
      <PageHeader title="Global macro view"
                  subtitle="The market's mood, currencies, countries, oil, then what drove the S&P 500. Ready before the open." />
      <p className="-mt-6 text-sm"><a href="#spy" className="font-medium text-indigo-600 hover:underline">Go to what moved SPY</a></p>
      <MacroPanel />
      <DayView />
      <TrendView />
      <Heatmap />
    </div>
  )
}
