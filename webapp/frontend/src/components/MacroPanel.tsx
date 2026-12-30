import { api, type MacroView, type TodayMoves } from '../lib/api'
import { todayName } from '../lib/useToday'
import { useAsync } from '../lib/useAsync'
import { LABEL_TONE, pct, tone } from '../lib/macro'
import { BoardPanel, CompanyCdsPanel } from './BoardPanel'
import { CountryPanel, FxPanel } from './GlobalPanel'
import { TodayNote } from './TodayBits'
import { Badge, Card, Empty, ErrorBanner, Spinner } from './ui'

function ScoreLine({ h, cut }: { h: MacroView['history']; cut: number }) {
  const W = 420, H = 90
  const y = (v: number) => H / 2 - (v * H) / 2
  const x = (i: number) => (i * W) / Math.max(1, h.length - 1)
  return (
    <figure className="min-w-0">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Macro score over ${h.length} sessions, now ${h[h.length - 1]?.score}`}>
        <rect x={0} y={y(cut)} width={W} height={y(-cut) - y(cut)} className="fill-gray-100" />
        <polyline points={h.map((p, i) => `${x(i)},${y(p.score)}`).join(' ')} fill="none" strokeWidth={2} className="stroke-indigo-600" vectorEffect="non-scaling-stroke" />
      </svg>
      <figcaption className="flex justify-between text-[11px] text-gray-400"><span>{h[0]?.date}</span><span>grey band = mixed</span><span>{h[h.length - 1]?.date}</span></figcaption>
    </figure>
  )
}

const MARK = { 1: ['+', 'text-emerald-700', 'good'], 0: ['=', 'text-gray-400', 'flat'], [-1]: ['−', 'text-red-700', 'bad'] } as Record<number, string[]>

export default function MacroPanel({ today }: { today: TodayMoves | null }) {
  const { data: m, loading, error } = useAsync(() => api.morning(), [])
  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={error} />
  const v = m?.macro
  if (!v) return <Empty message="No macro view yet. It is built weekdays at 5:45 and 6:15 AM PT" />
  const o = v.oil
  const crude = (k: 'WTI' | 'BRENT') => { const x = today?.values[k]; return x?.price ? `$${x.price.toFixed(2)} (${pct(x.move)})` : '—' }
  const built = new Date(v.generated_at).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
  return (
    <section className="space-y-4">
      <TodayNote t={today} />
      <Card className="p-5">
        <div className="grid gap-6 lg:grid-cols-2">
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-lg font-semibold text-gray-900">Macro view</h2>
              <Badge tone={LABEL_TONE[v.label]}>{v.label}</Badge>
              <span className="tnum text-xl font-semibold text-gray-900">{v.score.toFixed(2)}</span>
            </div>
            <p className="mt-2 text-sm text-gray-700">{v.stance}</p>
            <p className="tnum mt-2 text-xs text-gray-500">A week ago {v.week_ago.toFixed(2)}, a month ago {v.month_ago.toFixed(2)}. The scale runs from -1 to +1.</p>
            <p className="mt-1 text-xs text-gray-400">
              Built {built} PT {v.pre_market ? `with prices traded since the ${v.last_session} close (score at the close ${v.at_close.toFixed(2)})` : `on the ${v.last_session} close`}.
              {v.failed_at && ' The latest refresh failed.'}
              {v.not_refreshed.length > 0 && ` Using stored figures for ${v.not_refreshed.join(', ')}.`}
            </p>
          </div>
          <ScoreLine h={v.history} cut={v.cut} />
        </div>
        <p className="mt-4 border-t border-gray-100 pt-3 text-xs text-gray-500">
          It measures danger, not direction. Since 2010 the S&P 500 closed 5%+ lower within a month 41% of the time after risk-off and 11% after risk-on, but its average month was about the same after both.
        </p>
      </Card>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {v.groups.map((g) => (
          <Card key={g.name} className="p-4">
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="text-sm font-semibold text-gray-800">{g.name}</h3>
              <span className={`tnum text-sm font-semibold ${tone(g.score)}`}>{g.score > 0 ? '+' : ''}{g.score.toFixed(2)}</span>
            </div>
            <ul className="mt-2 space-y-1.5 text-xs">
              {g.checks.map((c) => {
                const k = c.sign == null ? ['?', 'text-gray-400', 'no data'] : MARK[c.sign]
                return (
                  <li key={c.name} className="flex items-baseline gap-2">
                    <span className={`w-3 shrink-0 text-center font-bold ${k[1]}`} aria-label={k[2]} title={`${k[2]} for stocks`}>{k[0]}</span>
                    <span className="flex-1 text-gray-600">{c.name}</span>
                    <span className="tnum shrink-0 text-gray-800">{c.value}</span>
                  </li>
                )
              })}
            </ul>
          </Card>
        ))}
      </div>

      <BoardPanel b={m?.board} today={today} />
      <CompanyCdsPanel c={m?.company_cds} />
      <FxPanel fx={m?.fx} today={today} />
      <CountryPanel countries={m?.countries} fx={m?.fx} today={today} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-gray-800">Oil: {o.trend}{o.supply && `, near-term supply ${o.supply}`}</h3>
          <dl className="tnum mt-2 grid grid-cols-2 gap-x-6 gap-y-1.5 text-sm">
            {([...(today?.on ? [[`US crude futures, ${todayName(today).toLowerCase()}`, crude('WTI')], [`Brent futures, ${todayName(today).toLowerCase()}`, crude('BRENT')]] : []), ['US crude (WTI)', o.wti ? `$${o.wti.value.toFixed(2)} (${o.wti.date.slice(5)})` : '—'], ['Brent', o.brent ? `$${o.brent.value.toFixed(2)} (${o.brent.date.slice(5)})` : '—'],
              ['1 month', pct(o.month)], ['3 months', pct(o.quarter)], ['vs 50-day', pct(o.vs_50)], ['vs 200-day', pct(o.vs_200)],
              ['Near vs later contracts, 3 months', pct(o.curve)], ['Energy stocks, 3 months', pct(o.energy_quarter)]] as [string, string][]).map(([k, x]) => (
              <div key={k} className="flex justify-between gap-2 border-t border-gray-100 pt-1.5"><dt className="text-gray-500">{k}</dt><dd className="text-gray-900">{x}</dd></div>
            ))}
          </dl>
          <p className="mt-2 text-[11px] text-gray-400">Changes and averages use the oil fund USO. Near contracts gaining on later ones means tighter supply. Spot prices come out several days late.</p>
        </Card>
        <Card className="p-4">
          <h3 className="mb-1 text-sm font-semibold text-gray-800">World markets (US-listed funds, in dollars)</h3>
          <table className="tnum w-full text-sm">
            <thead><tr className="text-xs text-gray-400"><th className="py-1 text-left font-medium">Market</th>{today?.on && <th className="text-right font-semibold text-gray-900">{todayName(today)}</th>}<th className="text-right font-medium">1 month</th><th className="text-right font-medium">3 months</th><th className="text-right font-medium">vs 200-day</th></tr></thead>
            <tbody>
              {[...v.world].sort((a, b) => b.vs_200 - a.vs_200).map((w) => (
                <tr key={w.ticker} className="border-t border-gray-100">
                  <td className="py-1 text-gray-700">{w.name}</td>{today?.on && <td className={`text-right ${tone(today.values[w.ticker]?.move)}`}>{pct(today.values[w.ticker]?.move)}</td>}
                  <td className={`text-right ${tone(w.month)}`}>{pct(w.month)}</td><td className={`text-right ${tone(w.quarter)}`}>{pct(w.quarter)}</td><td className={`text-right font-medium ${tone(w.vs_200)}`}>{pct(w.vs_200)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </section>
  )
}
