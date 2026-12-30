import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import MacroPanel from '../components/MacroPanel'
import { api, type TodayMoves } from '../lib/api'
import { todayName, useToday } from '../lib/useToday'
import { tone } from '../lib/macro'
import { useAsync } from '../lib/useAsync'
import { Card, PageHeader, Spinner, ErrorBanner } from '../components/ui'

const num = (v: number | null) => (v == null ? '—' : Math.abs(v) < 0.0005 ? '0.0' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}`)

// ---- ETF daily returns ----------------------------------------------------------------

/** Text colour gives the direction, shading the size: none under 0.5%, light to 1.5%, dark above. */
function shade(v: number | null): string {
  if (v == null || Math.abs(v) < 0.0005) return 'text-gray-500'
  const a = Math.abs(v), up = v > 0
  if (a >= 0.015) return up ? 'bg-emerald-300 font-semibold text-emerald-950' : 'bg-red-300 font-semibold text-red-950'
  if (a >= 0.005) return up ? 'bg-emerald-100 text-emerald-900' : 'bg-red-100 text-red-900'
  return up ? 'text-emerald-700' : 'text-red-700'
}
const day = (d: string) => new Date(`${d}T12:00:00Z`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })
const total = (rets: (number | null)[]) => (rets.some((v) => v == null) ? null : rets.reduce<number>((a, v) => a * (1 + v!), 1) - 1)

function DailyReturns({ today }: { today: TodayMoves | null }) {
  const [days, setDays] = useState(10)
  const { data: h, loading, error } = useAsync(() => api.marketHeatmap(days), [days])
  const live = h && today?.on && today.date && h.dates[h.dates.length - 1] < today.date ? today : null      // until the evening run stores the day
  const cols = h ? h.dates.map((d, i) => [d, i] as const).reverse() : []                                          // newest first, next to Today
  const span = days + 2 + (live ? 1 : 0)
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-gray-900">ETF daily returns</h2>
        <div className="flex rounded-lg border border-gray-200 p-0.5 text-sm" role="group" aria-label="Number of days">
          {[5, 10, 20, 30].map((d) => (
            <button key={d} type="button" aria-pressed={d === days} onClick={() => setDays(d)} className={`rounded-md px-3 py-1 ${d === days ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{d} days</button>
          ))}
        </div>
      </div>
      <p className="mt-1 text-xs text-gray-500">Each day's return in percent, newest first. Light shading is a move of 0.5% or more, dark is 1.5% or more. The total covers the {days} closed days{live ? ' and leaves out today' : ''}.</p>
      {error && <ErrorBanner message={error} />}
      {!h && loading && <Spinner />}
      {h && (
        <div className={`mt-3 overflow-x-auto ${loading ? 'opacity-70' : ''}`}>
          <table className="tnum w-full text-[13px]">
            <thead><tr className="whitespace-nowrap text-right text-xs text-gray-500">
              <th className="sticky left-0 bg-white py-1 pr-3 text-left font-medium">Fund</th><th className="px-2 font-medium">{days}-day total</th>
              {live && <th className="px-2 font-semibold text-gray-900">{todayName(live)}</th>}
              {cols.map(([d]) => <th key={d} className="px-2 font-medium">{day(d)}</th>)}
            </tr></thead>
            <tbody>{h.rows.map((r, k) => {
              const sum = total(r.rets), now = live?.values[r.ticker]?.move ?? null
              return (
                <Fragment key={r.ticker}>
                  {r.group !== h.rows[k - 1]?.group && <tr><th colSpan={span} scope="colgroup" className="pb-1 pt-4 text-left text-xs font-semibold text-gray-700"><span className="sticky left-0">{r.group}</span></th></tr>}
                  <tr className="border-t border-gray-100 text-right">
                    <td className="sticky left-0 whitespace-nowrap bg-white py-1 pr-3 text-left"><span className="font-semibold text-gray-900">{r.ticker}</span> <span className="text-xs text-gray-500">{r.label}</span></td>
                    <td className={`px-2 font-semibold ${tone(sum)}`}>{num(sum)}</td>
                    {live && <td className={`px-2 ${shade(now)}`}>{num(now)}</td>}
                    {cols.map(([d, i]) => <td key={d} className={`px-2 ${shade(r.rets[i])}`}>{num(r.rets[i])}</td>)}
                  </tr>
                </Fragment>
              )
            })}</tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

// ---- page -------------------------------------------------------------------------

export default function Market() {
  const today = useToday('macro')
  return (
    <div className="space-y-10">
      <PageHeader title="Global macro view"
                  subtitle="The market's mood, currencies, countries and oil. Ready before the open." />
      <p className="-mt-6 text-sm"><Link to="/spy" className="font-medium text-indigo-600 hover:underline">See what moved SPY, the Nasdaq and other indexes</Link></p>
      <MacroPanel today={today} />
      <DailyReturns today={today} />
    </div>
  )
}
