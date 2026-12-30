import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import type { BoardRow, MorningResponse, TodayMoves } from '../lib/api'
import { clock, todayName } from '../lib/useToday'
import { pct, tone } from '../lib/macro'
import { Missing } from './GlobalPanel'
import { Badge, Card } from './ui'

export const PERIODS = ['1D', '3D', '5D', '10D', '1M', '3M', '6M', '1Y', 'YTD']
type Row = BoardRow & { note?: string | null }

export function move(v: number | null | undefined, unit: BoardRow['unit']): string {
  if (v == null) return '—'
  if (unit === 'pct') return pct(v)
  const x = Number(v.toFixed(unit === 'pts' ? 1 : 0))
  return x === 0 ? '0' : `${x > 0 ? '+' : ''}${x}`
}
function level(r: BoardRow, v = r.level): string {
  if (r.unit === 'bp') return `${v.toFixed(2)}%`
  if (r.unit === 'bps') return v.toFixed(0)
  const d = r.unit === 'pct' && v < 10 ? 4 : v < 10000 ? 2 : 0
  return v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })
}
/** Colour = direction; depth = how unusual the move is for this market. */
export function heat(v: number | null | undefined, z: number | null | undefined, worseUp: boolean): string {
  if (v == null || v === 0) return 'text-gray-500'
  const good = (v > 0) !== worseUp
  const d = z == null ? 0 : Math.abs(z)
  if (d >= 2) return good ? 'bg-emerald-300 text-emerald-950 font-semibold' : 'bg-red-300 text-red-950 font-semibold'
  if (d >= 1) return good ? 'bg-emerald-100 text-emerald-900' : 'bg-red-100 text-red-900'
  return good ? 'text-emerald-700' : 'text-red-700'
}

export function Range({ v }: { v: number | null }) {
  if (v == null) return <span className="text-gray-300">—</span>
  return (
    <span className="relative ml-auto block h-1.5 w-10 rounded bg-gray-200" role="img" aria-label={`${Math.round(v * 100)}% of the way from the year's low to its high`} title={`${Math.round(v * 100)}% of the way from the year's low to its high`}>
      <span className="absolute -top-0.5 h-2.5 w-1 rounded-sm bg-gray-700" style={{ left: `calc(${v * 100}% - 2px)` }} />
    </span>
  )
}

/** The close that today's move is measured from, so that close, price and move always agree. */
function lastClose(r: BoardRow, today: TodayMoves): number {
  const v = today.values[r.id]
  if (v?.price == null) return r.level
  return r.unit === 'pct' ? v.price / (1 + v.move) : v.price - v.move / (r.unit === 'bp' ? 100 : 1)
}

/** Today's move, shaded by the same yardstick as the row's 1D move. */
export function TodayCell({ r, id, today }: { r: Pick<BoardRow, 'moves' | 'z' | 'unit' | 'worse_up'>; id: string; today: TodayMoves }) {
  const v = today.values[id]
  if (!v) return <td className="px-1.5 text-gray-300" title="No price for today yet">—</td>
  const z = r.z['1D'] && r.moves['1D'] ? (v.move * r.z['1D']) / r.moves['1D'] : null
  return <td className={`px-1.5 ${heat(v.move, z, r.worse_up)}`} title={`${clock(v.at)}${z != null ? `, ${Math.abs(z).toFixed(1)} times its normal 1D move` : ''}`}>{move(v.move, r.unit)}</td>
}

export function MovesTable({ groups, noteTitle, today }: { groups: { name: string; rows: Row[] }[]; noteTitle?: string; today?: TodayMoves | null }) {
  const live = today?.on ? today : null
  const early = groups.some((g) => g.rows.some((r) => r.now != null))
  const cols = 4 + PERIODS.length + (early ? 1 : 0) + (live ? 1 : 0) + (noteTitle ? 1 : 0)
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="tnum w-full min-w-[980px] text-[13px]">
        <thead><tr className="text-right text-xs text-gray-500">
          <th className="sticky left-0 bg-white py-1 text-left font-medium">Market</th><th className="px-1.5 font-medium">{live ? 'Last close' : 'Level'}</th>
          {live && <th className="px-1.5 font-semibold text-gray-900">Price now</th>}
          {live && <th className="px-1.5 font-semibold text-gray-900">{todayName(live)}</th>}
          {early && <th className="px-1.5 font-medium" title="Change from the last close to this morning, before the open">Pre</th>}
          {PERIODS.map((p) => <th key={p} className="px-1.5 font-medium">{p}</th>)}
          <th className="px-1.5 font-medium">1-year range</th>{noteTitle && <th className="pl-3 text-left font-medium">{noteTitle}</th>}{!live && <th className="pl-2 font-medium">As of</th>}
        </tr></thead>
        <tbody>
          {groups.map((g) => (
            <Fragment key={g.name}>
              {g.name && <tr><th colSpan={cols} scope="colgroup" className="pb-1 pt-4 text-left text-xs font-semibold text-gray-700">
                {g.name}{g.rows[0] && g.rows[0].unit !== 'pct' && <span className="font-normal text-gray-400"> changes in {g.rows[0].unit === 'pts' ? 'points' : 'basis points'}</span>}
              </th></tr>}
              {g.rows.map((r) => (
                <tr key={r.id} className="border-t border-gray-100 text-right">
                  <td className="sticky left-0 whitespace-nowrap bg-white py-1 pr-1 text-left text-gray-800">{r.name}</td>
                  <td className={`px-1.5 ${live ? 'text-gray-500' : 'text-gray-700'}`}>{live ? level(r, lastClose(r, live)) : level(r)}</td>
                  {live && <td className="px-1.5 font-semibold text-gray-900">{live.values[r.id]?.price != null ? level(r, live.values[r.id].price) : <span className={`whitespace-nowrap text-xs font-normal ${r.stale ? 'text-amber-700' : 'text-gray-400'}`}>as of {r.date.slice(5)}</span>}</td>}
                  {live && <TodayCell r={r} id={r.id} today={live} />}
                  {early && <td className={`px-1.5 ${tone(r.now)}`}>{r.now == null ? '' : pct(r.now)}</td>}
                  {PERIODS.map((p) => <td key={p} className={`px-1.5 ${heat(r.moves[p], r.z[p], r.worse_up)}`} title={r.z[p] != null ? `${Math.abs(r.z[p]!).toFixed(1)} times its normal ${p} move` : undefined}>{move(r.moves[p], r.unit)}</td>)}
                  <td className="px-1.5"><Range v={r.range} /></td>
                  {noteTitle && <td className="whitespace-nowrap pl-3 text-left text-gray-600">{r.note}</td>}
                  {!live && <td className={`whitespace-nowrap pl-2 text-xs ${r.stale ? 'font-medium text-amber-700' : 'text-gray-400'}`}>{r.date.slice(5)}{r.stale && ' old'}</td>}
                </tr>
              ))}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function BoardPanel({ b, today }: { b: MorningResponse['board']; today: TodayMoves | null }) {
  if (!b) return <Missing title="Markets board" />
  const words: Record<string, string> = { '1D': 'in a day', '5D': 'in 5 days', '1M': 'in a month' }
  return (
    <Card className="p-4">
      <h3 className="text-base font-semibold text-gray-900">Markets board</h3>
      <p className="mt-1 text-xs text-gray-500">
        Green is up and red is down, except for yields, credit, volatility and the Italy and France gaps, where a rise hurts stocks and is red. Shading means the move is large for that market: light is 1 to 2 times normal, dark is more than 2 times. 1M is 21 trading days.
        {b.failed_at && <span className="text-amber-700"> The latest refresh failed.</span>}
        {b.missing.length > 0 && <span className="text-amber-700"> No data: {b.missing.join(', ')}.</span>}
      </p>
      <div className="mt-3 rounded-lg bg-gray-50 p-3">
        <div className="text-xs font-semibold text-gray-700">What stands out</div>
        {b.unusual.length === 0 ? <p className="mt-1 text-sm text-gray-500">Nothing moved more than twice its normal amount.</p> : (
          <ul className="mt-1 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
            {b.unusual.map((u) => (
              <li key={u.group + u.name} className="text-gray-700">
                {u.name} <span className="text-xs text-gray-400">({u.group.toLowerCase()})</span>{' '}
                <b className={`tnum ${(u.move > 0) !== u.worse_up ? 'text-emerald-700' : 'text-red-700'}`}>{move(u.move, u.unit)}{u.unit === 'bp' || u.unit === 'bps' ? ' bp' : u.unit === 'pts' ? ' points' : ''}</b> {words[u.period]}, {Math.abs(u.z).toFixed(1)}x normal
              </li>
            ))}
          </ul>
        )}
      </div>
      <MovesTable groups={b.groups} today={today} />
      {today?.on && <p className="mt-2 text-xs text-gray-500">Hover a figure under {todayName(today)} for its time. Default insurance and corporate bond spreads come out once a day, so they show the date of their last figure. Bond yields abroad and the US 2-year are from this morning.</p>}
    </Card>
  )
}

export function CompanyCdsPanel({ c }: { c: MorningResponse['company_cds'] }) {
  const [all, setAll] = useState(false)
  if (!c) return <Missing title="Company default insurance" />
  const worse = c.rows.filter((r) => r.worse)
  const shown = all ? c.rows : worse
  const bp = (v: number | null, p: number | null) => v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(0)} (${pct(p, 0)})`
  const cls = (v: number | null) => tone(v == null ? null : -v)
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold text-gray-900">Companies with worsening CDS</h3>
        <button type="button" onClick={() => setAll(!all)} className="text-xs font-medium text-indigo-600 hover:underline">
          {all ? `Show only the ${worse.length} getting worse` : `Show all ${c.rows.length} companies`}
        </button>
      </div>
      <p className="mt-1 text-xs text-gray-500">
        A CDS is insurance against a company failing to pay its debt; a rising price means lenders are more worried. Worsening = up 10+ basis points and 10%+ over a month, or over three months and not already easing. Five-year, in basis points a year.
      </p>
      {shown.length === 0 ? <p className="mt-3 text-sm text-gray-500">None right now.</p> : (
        <div className="mt-3 overflow-x-auto">
          <table className="tnum w-full min-w-[720px] text-sm">
            <thead><tr className="text-right text-xs text-gray-500">
              <th className="py-1 text-left font-medium">Company</th><th className="font-medium">CDS now</th><th className="font-medium">1 month</th><th className="font-medium">3 months</th>
              <th className="font-medium">Stock, 1 month</th><th className="font-medium">Quotes, 2 weeks</th><th className="font-medium">Last trade</th><th className="pl-4 text-left font-medium" />
            </tr></thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.name} className="border-t border-gray-100 text-right">
                  <td className="py-1.5 text-left text-gray-800">{r.ticker ? <Link to={`/research?ticker=${r.ticker}`} className="font-semibold text-indigo-700 hover:underline">{r.ticker}</Link> : <span className="text-gray-400">no ticker</span>} <span className="text-gray-600">{r.name}</span></td>
                  <td className="font-semibold text-gray-900">{r.spread.toFixed(0)}</td>
                  <td className={cls(r.month)}>{bp(r.month, r.month_pct)}</td><td className={cls(r.quarter)}>{bp(r.quarter, r.quarter_pct)}</td>
                  <td className={tone(r.stock_month)}>{pct(r.stock_month)}</td><td className="text-gray-500">{r.quotes}</td><td className="text-gray-500">{r.last.slice(5)}</td>
                  <td className="pl-4 text-left">{r.quiet_stock ? <Badge tone="amber">stock hasn't reacted</Badge> : r.better ? <Badge tone="green">improving</Badge> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-gray-400">
        From public trade reports up to {c.as_of}, using only trades that state a spread. Company CDS trade thinly, so many companies are missing{c.contradictory > 0 && `, and ${c.contradictory} with contradictory quotes are left out`}. Not a tested trading signal.
      </p>
    </Card>
  )
}
