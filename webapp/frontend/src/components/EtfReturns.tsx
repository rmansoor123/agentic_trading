import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type EtfCompare, type EtfSummary, type MarketEtf, type MarketEtfs, type TodayMoves } from '../lib/api'
import { pct, tone } from '../lib/macro'
import { useAsync } from '../lib/useAsync'
import { todayName } from '../lib/useToday'
import { Card, ErrorBanner, Spinner } from './ui'

const PERIODS: [string, string][] = [['5D', '5 days'], ['10D', '10 days'], ['20D', '20 days'], ['30D', '30 days'], ['2M', '2 months'], ['3M', '3 months'], ['6M', '6 months'], ['YTD', 'YTD'], ['1Y', '1 year'], ['2Y', '2 years']]
const num = (v: number | null) => (v == null ? '—' : Math.abs(v) < 0.0005 ? '0.0' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}`)
const day = (d: string, year = false) => new Date(`${d}T12:00:00Z`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC', ...(year ? { year: 'numeric' } : {}) })

/** Text colour gives the direction, shading the size: none under 0.5%, light to 1.5%, dark above. */
function shade(v: number | null): string {
  if (v == null || Math.abs(v) < 0.0005) return 'text-gray-500'
  const a = Math.abs(v), up = v > 0
  if (a >= 0.015) return up ? 'bg-emerald-300 font-semibold text-emerald-950' : 'bg-red-300 font-semibold text-red-950'
  if (a >= 0.005) return up ? 'bg-emerald-100 text-emerald-900' : 'bg-red-100 text-red-900'
  return up ? 'text-emerald-700' : 'text-red-700'
}

function Fund({ r }: { r: MarketEtf }) {
  return <td className="sticky left-0 z-10 whitespace-nowrap bg-white py-1 pr-3 text-left"><Link to={`/research?ticker=${r.ticker}`} className="font-semibold text-gray-900 hover:text-indigo-700">{r.ticker}</Link> <span className="text-xs text-gray-500">{r.label}</span></td>
}
function Group({ name, span }: { name: string; span: number }) {
  return <tr><th colSpan={span} scope="colgroup" className="pb-1 pt-4 text-left text-xs font-semibold text-gray-700"><span className="sticky left-0">{name}</span></th></tr>
}

const COMPARE: [EtfCompare, string][] = [['6M', 'the last 126 trading days'], ['YTD', 'since the last close of last year'], ['1Y', 'the last 252 trading days'], ['3Y', 'three years, in total'], ['5Y', 'five years, in total'], ['10Y', 'ten years, in total']]
const isCompare = (k: string): k is EtfCompare => COMPARE.some(([c]) => c === k)
/** Headings stay in view while the table scrolls; the first one stays at the left as well. */
const HEAD = 'sticky top-0 z-20 bg-white py-2 shadow-[inset_0_-1px_0_#d1d5db]', CORNER = 'sticky left-0 top-0 z-30 bg-white py-2 pr-3 text-left font-medium shadow-[inset_0_-1px_0_#d1d5db]'
const big = (v: number | null) => (v != null && Math.abs(v) >= 1 ? `${v > 0 ? '+' : ''}${Math.round(v * 100).toLocaleString('en-US')}%` : pct(v))

function SortHead({ on, title, onClick, first, children }: { on: boolean; title: string; onClick: () => void; first?: boolean; children: string }) {
  return <th className={`${HEAD} px-2 font-medium ${first ? 'border-l border-gray-200' : ''}`} aria-sort={on ? 'descending' : undefined}><button type="button" title={title} onClick={onClick} className={on ? 'font-semibold text-indigo-700' : 'hover:text-gray-900'}>{children}{on ? ' ↓' : ''}</button></th>
}
function CompareHeads({ sort, setSort }: { sort: string; setSort: (k: EtfCompare) => void }) {
  return <>{COMPARE.map(([k, title], i) => <SortHead key={k} first={!i} on={sort === k} title={`Return over ${title}, to the last close`} onClick={() => setSort(k)}>{k}</SortHead>)}</>
}
function CompareCells({ r }: { r: MarketEtf }) {
  return <>{COMPARE.map(([k], i) => <td key={k} className={`px-2 ${i ? '' : 'border-l border-gray-200'} ${tone(r.compare[k])}`}>{big(r.compare[k])}</td>)}</>
}

function Daily({ h, rows: all, live, flat }: { h: MarketEtfs; rows: MarketEtf[]; live: TodayMoves | null; flat: boolean }) {
  const [sort, setSort] = useState<'ret' | EtfCompare>('ret')
  const rows = arrange(all, (r) => (sort === 'ret' ? r.summary?.ret : r.compare[sort]) ?? -Infinity, flat)
  const cols = h.dates.map((d, i) => [d, i] as const).reverse()                    // newest first, next to Today
  return (
    <table className="tnum w-full text-[13px]">
      <thead><tr className="whitespace-nowrap text-right text-xs text-gray-500">
        <th className={CORNER}>Fund</th><SortHead on={sort === 'ret'} title="Over the days shown" onClick={() => setSort('ret')}>{`${h.days}-day total`}</SortHead>
        <CompareHeads sort={sort} setSort={setSort} />
        {live && <th className={`${HEAD} border-l border-gray-200 px-2 font-semibold text-gray-900`}>{todayName(live)}</th>}
        {cols.map(([d]) => <th key={d} className={`${HEAD} px-2 font-medium`}>{day(d)}</th>)}
      </tr></thead>
      <tbody>{rows.map((r, k) => {
        const sum = r.summary?.ret ?? null, now = live?.values[r.ticker]?.move ?? null
        return (
          <Fragment key={r.ticker}>
            {!flat && r.group !== rows[k - 1]?.group && <Group name={r.group} span={cols.length + COMPARE.length + (live ? 3 : 2)} />}
            <tr className="border-t border-gray-100 text-right">
              <Fund r={r} /><td className={`px-2 font-semibold ${tone(sum)}`}>{num(sum)}</td><CompareCells r={r} />
              {live && <td className={`px-2 ${shade(now)}`}>{num(now)}</td>}
              {cols.map(([d, i]) => <td key={d} className={`px-2 ${shade(r.rets[i])}`}>{num(r.rets[i])}</td>)}
            </tr>
          </Fragment>
        )
      })}</tbody>
    </table>
  )
}

const mean = (x: number[]) => x.reduce((a, v) => a + v, 0) / x.length

/** One button an area: its average fund over the period, best first. Clicking shows only that area. */
function Areas({ rows, area, setArea }: { rows: MarketEtf[]; area: string; setArea: (a: string) => void }) {
  const list = [...new Set(rows.map((r) => r.group))].map((name) => {
    const v = rows.filter((r) => r.group === name && r.summary).map((r) => r.summary!.ret)
    return { name, avg: v.length ? mean(v) : null }
  }).sort((a, b) => (b.avg ?? -9) - (a.avg ?? -9))
  const cls = (on: boolean) => `rounded-lg border px-2.5 py-1 text-left text-xs ${on ? 'border-indigo-600 bg-indigo-50 text-indigo-800' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'}`
  return (
    <div className="mt-3">
      <div className="mb-1.5 text-xs font-semibold text-gray-700">Average return by area, best first</div>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Area">
        <button type="button" aria-pressed={!area} onClick={() => setArea('')} className={cls(!area)}>All areas</button>
        {list.map((a) => <button key={a.name} type="button" aria-pressed={area === a.name} onClick={() => setArea(area === a.name ? '' : a.name)} className={cls(area === a.name)}>{a.name} <span className={`tnum font-semibold ${tone(a.avg)}`}>{pct(a.avg)}</span></button>)}
      </div>
    </div>
  )
}

function Leaders({ rows }: { rows: MarketEtf[] }) {
  const ranked = rows.filter((r) => r.summary && r.group !== 'Benchmarks').sort((a, b) => b.summary!.ret - a.summary!.ret)
  const spy = rows.find((r) => r.ticker === 'SPY')?.summary, beat = ranked.filter((r) => (r.summary!.vs_spy ?? 0) > 0).length
  const names = (x: MarketEtf[]) => x.map((r) => `${r.label} (${r.ticker}) ${pct(r.summary!.ret)}`).join(', ')
  return (
    <div className="mt-3 space-y-1 rounded-lg bg-gray-50 p-3 text-sm text-gray-700">
      <p><b className="font-semibold text-emerald-800">Strongest:</b> {names(ranked.slice(0, 6))}</p>
      <p><b className="font-semibold text-red-800">Weakest:</b> {names(ranked.slice(-6).reverse())}</p>
      {spy && <p><b className="font-semibold text-gray-900">S&P 500:</b> {pct(spy.ret)}. {beat} of the {ranked.length} other funds did better.</p>}
    </div>
  )
}

/** The rows in the order shown: area by area, or all funds in one ranking. */
function arrange(rows: MarketEtf[], value: (r: MarketEtf) => number, flat: boolean): MarketEtf[] {
  const best = (a: MarketEtf, b: MarketEtf) => value(b) - value(a)
  return flat ? [...rows].sort(best) : [...new Set(rows.map((r) => r.group))].flatMap((g) => rows.filter((r) => r.group === g).sort(best))
}

type SortKey = 'ret' | 'vs_spy' | 'month' | 'up' | 'fall' | 'from_high'
const COLUMNS: [SortKey, string, string][] = [
  ['ret', 'Return', 'Over the whole period'], ['vs_spy', 'vs S&P 500', "Its return minus SPY's, in percentage points"], ['month', 'Last month', 'The last 21 trading days of the period'],
  ['up', 'Days up', 'Days with a gain, and their share of all days'], ['fall', 'Biggest fall', 'The largest drop from a high to a later low, on closing prices'], ['from_high', 'From its high', "The last close against the period's highest close"]]

function Line({ v }: { v: number[] }) {
  const lo = Math.min(...v), hi = Math.max(...v), y = (x: number) => 24 - ((x - lo) / (hi - lo || 1)) * 22
  return (
    <svg width="110" height="26" className="ml-auto block" role="img" aria-label="Price over the period; the grey line is where it started">
      <line x1="0" x2="110" y1={y(v[0])} y2={y(v[0])} className="stroke-gray-300" strokeDasharray="2 3" />
      <polyline points={v.map((x, i) => `${(i / (v.length - 1)) * 108 + 1},${y(x)}`).join(' ')} fill="none" strokeWidth="1.5" strokeLinejoin="round" className={v[v.length - 1] >= v[0] ? 'stroke-emerald-600' : 'stroke-red-600'} />
    </svg>
  )
}

function Summary({ h, rows: all, live, flat }: { h: MarketEtfs; rows: MarketEtf[]; live: TodayMoves | null; flat: boolean }) {
  const [sort, setSort] = useState<SortKey | EtfCompare>('ret')
  const rows = arrange(all, (r) => (isCompare(sort) ? r.compare[sort] : r.summary?.[sort]) ?? -Infinity, flat)
  const cell = (s: EtfSummary, k: SortKey) => {
    if (k === 'up') return <td key={k} className="px-2 text-gray-800">{s.up} <span className="text-xs text-gray-500">{Math.round((s.up / h.days) * 100)}%</span></td>
    const v = s[k], plain = k === 'fall' || k === 'from_high'
    return <td key={k} className={`px-2 ${k === 'ret' ? 'font-semibold' : ''} ${plain ? 'text-gray-800' : tone(v)}`}>{plain && Math.abs(v!) < 0.0005 ? (k === 'fall' ? '0.0%' : 'at its high') : k === 'vs_spy' ? num(v) : pct(v)}</td>
  }
  return (
      <table className="tnum w-full min-w-[1080px] text-[13px]">
        <thead><tr className="whitespace-nowrap text-right text-xs text-gray-500">
          <th className={CORNER}>Fund</th>
          {COLUMNS.map(([k, label, title]) => <SortHead key={k} on={sort === k} title={title} onClick={() => setSort(k)}>{label}</SortHead>)}
          <CompareHeads sort={sort} setSort={setSort} />
          {live && <th className={`${HEAD} border-l border-gray-200 px-2 font-semibold text-gray-900`}>{todayName(live)}</th>}<th className={`${HEAD} pl-2 font-medium`}>Price line</th>
        </tr></thead>
        <tbody>{rows.map((r, k) => (
          <Fragment key={r.ticker}>
            {!flat && r.group !== rows[k - 1]?.group && <Group name={r.group} span={COLUMNS.length + COMPARE.length + (live ? 3 : 2)} />}
            <tr className="border-t border-gray-100 text-right">
              <Fund r={r} />
              {r.summary ? COLUMNS.map(([c]) => cell(r.summary!, c)) : <td colSpan={COLUMNS.length} className="px-2 text-xs text-gray-400">did not trade for the whole period</td>}
              <CompareCells r={r} />
              {live && <td className={`px-2 ${tone(live.values[r.ticker]?.move)}`}>{pct(live.values[r.ticker]?.move)}</td>}
              <td className="pl-2">{r.summary && r.summary.line.length > 1 && <Line v={r.summary.line} />}</td>
            </tr>
          </Fragment>
        ))}</tbody>
      </table>
  )
}

export default function EtfReturns({ today }: { today: TodayMoves | null }) {
  const [pick, setPick] = useState<{ period?: string; start?: string; end?: string }>({ period: '10D' })
  const [area, setArea] = useState('')
  const [flat, setFlat] = useState(false)
  const { data: h, loading, error } = useAsync(() => api.marketEtfs(pick), [pick.period, pick.start, pick.end])
  const live = h && today?.on && today.date && h.newest < today.date ? today : null           // until the evening run stores the day
  const shown = (h?.rows ?? []).filter((r) => !area || r.group === area)
  const range = (start: string, end: string) => { if (start && end) setPick(start <= end ? { start, end } : { start: end, end: start }) }
  const field = 'rounded-md border border-gray-200 bg-white px-2 py-1 text-sm text-gray-700'
  return (
    <Card className="p-4">
      <h2 className="text-base font-semibold text-gray-900">ETF returns</h2>
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex flex-wrap rounded-lg border border-gray-200 p-0.5 text-sm" role="group" aria-label="Period">
          {PERIODS.map(([k, label]) => (
            <button key={k} type="button" aria-pressed={pick.period === k} onClick={() => setPick({ period: k })} className={`rounded-md px-2.5 py-1 ${pick.period === k ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{label}</button>
          ))}
        </div>
        {h && (
          <div className="flex items-center gap-2 text-sm text-gray-600">
            <label className="flex items-center gap-1.5">From <input type="date" className={field} min={h.oldest} max={h.newest} value={h.start} onChange={(e) => range(e.target.value, h.end)} /></label>
            <label className="flex items-center gap-1.5">to <input type="date" className={field} min={h.oldest} max={h.newest} value={h.end} onChange={(e) => range(h.start, e.target.value)} /></label>
          </div>
        )}
      </div>
      {h && <p className="mt-2 text-xs text-gray-500">{day(h.start, true)} to {day(h.end, true)}, {h.days} trading day{h.days === 1 ? '' : 's'}{live ? ', without today' : ''}. Dividends are included. The 6M to 10Y columns run to the last close whatever period you pick; — means the fund is younger than that. {h.daily
        ? "Each day's return in percent, newest first. Light shading is a move of 0.5% or more, dark is 1.5% or more."
        : 'Click a column to sort by it, and hover its name for what it means. Periods of 30 trading days or fewer show every day.'}</p>}
      {error && <ErrorBanner message={error} />}
      {!h && loading && <Spinner />}
      {h && <>
        <Areas rows={h.rows} area={area} setArea={setArea} />
        <Leaders rows={h.rows} />
        <div className="mt-3 flex w-fit rounded-lg border border-gray-200 p-0.5 text-sm" role="group" aria-label="Order">
          {([[false, 'Area by area'], [true, 'Rank all funds']] as [boolean, string][]).map(([k, label]) => <button key={label} type="button" aria-pressed={flat === k} onClick={() => setFlat(k)} className={`rounded-md px-3 py-1 ${flat === k ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{label}</button>)}
        </div>
        <div className={`mt-2 max-h-[80vh] overflow-auto ${loading ? 'opacity-70' : ''}`}>{h.daily ? <Daily h={h} rows={shown} live={live} flat={flat} /> : <Summary h={h} rows={shown} live={live} flat={flat} />}</div>
      </>}
    </Card>
  )
}
