import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import MacroPanel from '../components/MacroPanel'
import { api, type MarketHeatmap, type TodayMoves } from '../lib/api'
import { useToday } from '../lib/useToday'
import { diverging } from '../lib/diverging'
import { useAsync } from '../lib/useAsync'
import { signedPct } from '../lib/format'
import { Card, PageHeader, Spinner, ErrorBanner } from '../components/ui'

const ret = (v: number | null | undefined, dp = 2) => (v == null ? '—' : signedPct(v, dp))

// ---- heatmap ------------------------------------------------------------------------

function Heatmap({ today }: { today: TodayMoves | null }) {
  const [days, setDays] = useState(30)
  const { data: stored, loading, error } = useAsync(() => api.marketHeatmap(days), [days])
  const h = useMemo(() => {                    // today's live moves as the last column, until the evening run stores the day
    if (!stored || !today?.on || !today.date || stored.dates[stored.dates.length - 1] >= today.date) return stored
    return { dates: [...stored.dates, today.date], rows: stored.rows.map((r) => ({ ...r, rets: [...r.rets, today.values[r.ticker]?.move ?? null] })) }
  }, [stored, today])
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
  const today = useToday('macro')
  return (
    <div className="space-y-10">
      <PageHeader title="Global macro view"
                  subtitle="The market's mood, currencies, countries and oil. Ready before the open." />
      <p className="-mt-6 text-sm"><Link to="/spy" className="font-medium text-indigo-600 hover:underline">See what moved SPY, the Nasdaq and other indexes</Link></p>
      <MacroPanel today={today} />
      <Heatmap today={today} />
    </div>
  )
}
