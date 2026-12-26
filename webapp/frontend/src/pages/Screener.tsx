import { useMemo, useState } from 'react'
import { api, type BuiltInScreen, type Lead, type LeadFilters, type ScreensResponse } from '../lib/api'
import { Link } from 'react-router-dom'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct, mktcap } from '../lib/format'
import { PageHeader, Card, DirectionBadge, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'
import FilterBar from '../components/FilterBar'
import SecurityCard from '../components/SecurityCard'

const DRIVER_LABEL: Record<string, string> = {
  momentum: 'Mom', ma_crossover: 'Trend', mean_reversion: 'MeanRev',
}

function drivers(lead: Lead): string {
  // Use top_contributors (scored shape) if available; fall back to legacy contributions
  if (lead.top_contributors && lead.top_contributors.length) {
    return lead.top_contributors
      .slice(0, 2)
      .map((c) => `${DRIVER_LABEL[c.factor] ?? c.factor.replace(/_/g, ' ')} ${c.value >= 0 ? '▲' : '▼'}`)
      .join(' · ')
  }
  if (lead.contributions) {
    return Object.entries(lead.contributions)
      .filter(([, v]) => Math.abs(v) >= 40)
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
      .slice(0, 2)
      .map(([k, v]) => `${DRIVER_LABEL[k] ?? k} ${v >= 0 ? '▲' : '▼'}`)
      .join(' · ') || '—'
  }
  return '—'
}

function Custom() {
  const sectors = useAsync(() => api.sectors(), [])
  const [filters, setFilters] = useState<LeadFilters>({ direction: 'all', min_score: 0 })
  const [selected, setSelected] = useState<string | null>(null)

  const key = JSON.stringify(filters)
  const leads = useAsync(() => api.leads(filters), [key])

  const rows = leads.data?.leads ?? []
  const sel = useMemo(() => rows.find((r) => r.ticker === selected) ?? rows[0], [rows, selected])

  return (
    <div>
      <FilterBar
        filters={filters}
        sectors={sectors.data ?? []}
        matchCount={leads.data?.match_count ?? 0}
        totalMatches={leads.data?.total_matches}
        onChange={setFilters}
        onReset={() => setFilters({ direction: 'all', min_score: 0 })}
      />

      {leads.loading && <Spinner label="Screening…" />}
      {leads.error && <ErrorBanner message={leads.error} />}

      {leads.data && (rows.length === 0 ? (
        <Empty message="No leads match these filters. Loosen the criteria." />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.6fr_1fr]">
          <Card className="overflow-hidden">
            <div className="max-h-[70vh] overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-white">
                  <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-400">
                    <th className="px-3 py-3 font-medium">#</th>
                    <th className="px-3 py-3 font-medium">Ticker</th>
                    <th className="px-3 py-3 font-medium">Sector</th>
                    <th className="px-3 py-3 text-right font-medium">Mkt Cap</th>
                    <th className="px-3 py-3 font-medium">Dir</th>
                    <th className="px-3 py-3 text-right font-medium">Score</th>
                    <th className="px-3 py-3 text-right font-medium">Price</th>
                    <th className="px-3 py-3 font-medium">Drivers</th>
                    <th className="px-3 py-3 text-right font-medium">Recent</th>
                    <th className="px-3 py-3 text-right font-medium">Stop</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => {
                    const active = r.ticker === sel?.ticker
                    return (
                      <tr key={r.ticker} onClick={() => setSelected(r.ticker)}
                        className={`cursor-pointer border-b border-gray-50 transition-colors ${active ? 'bg-indigo-50' : 'hover:bg-gray-50'}`}>
                        <td className="tnum px-3 py-2.5 text-gray-400">{i + 1}</td>
                        <td className="px-3 py-2.5">
                          <div className="font-semibold text-gray-900">{r.ticker}</div>
                          <div className="max-w-[160px] truncate text-xs text-gray-400">{r.name}</div>
                        </td>
                        <td className="px-3 py-2.5 text-xs text-gray-500">{r.sector || '—'}</td>
                        <td className="tnum px-3 py-2.5 text-right text-gray-700">{mktcap(r.market_cap)}</td>
                        <td className="px-3 py-2.5"><DirectionBadge dir={r.direction} /></td>
                        <td className="tnum px-3 py-2.5 text-right font-medium text-gray-900">{r.composite_score.toFixed(2)}</td>
                        <td className="tnum px-3 py-2.5 text-right text-gray-700">{usd(r.current_price, 2)}</td>
                        <td className="px-3 py-2.5 text-xs text-gray-600">{drivers(r)}</td>
                        <td className={`tnum px-3 py-2.5 text-right ${(r.recent_return ?? 0) >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                          {signedPct(r.recent_return ?? 0)}
                        </td>
                        <td className="tnum px-3 py-2.5 text-right text-gray-700">{r.stop != null ? usd(r.stop, 2) : '—'}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Card>
          {sel && <SecurityCard lead={sel} />}
        </div>
      ))}
    </div>
  )
}

type Kind = 'move' | 'signed' | 'share' | 'times' | 'usd' | 'cap' | 'number' | 'count' | 'text'
const COLUMNS: Record<string, [string, Kind, string?]> = {
  close: ['Price', 'usd'], cap: ['Size', 'cap'], d5: ['5 days', 'move'], m1: ['1 month', 'move'], m3: ['3 months', 'move'], m6: ['6 months', 'move'], y1: ['1 year', 'move'],
  mom: ['12-1 month', 'move', 'Return from 12 months ago to 1 month ago'], spy_m1: ['vs S&P 1M', 'move'], spy_m3: ['vs S&P 3M', 'move'], spy_m6: ['vs S&P 6M', 'move'], spy_y1: ['vs S&P 1Y', 'move'],
  off_high: ['From 1Y high', 'move'], off_low: ['From 1Y low', 'move'], v50: ['vs 50-day', 'move'], v200: ['vs 200-day', 'move'], rsi: ['RSI', 'count'],
  volume_lean: ['Up/down money', 'times', 'Money traded on up days against down days, last 20 sessions'],
  pe: ['P/E', 'number'], pe_next: ['P/E next year', 'number'], pb: ['P/B', 'number'], ps: ['P/S', 'number'], ev_ebitda: ['EV/EBITDA', 'number'], debt_ebitda: ['Debt/EBITDA', 'number', 'Net debt against EBITDA. Below zero: more cash than debt'],
  pe_vs: ['P/E vs sector', 'move', 'Against the middle of its sector'], pe_next_vs: ['Next P/E vs sector', 'move', 'Against the middle of its sector'], ev_ebitda_vs: ['EV/EBITDA vs sector', 'move', 'Against the middle of its sector'], ps_vs: ['P/S vs sector', 'move', 'Against the middle of its sector'],
  cash_yield: ['Cash flow yield', 'share', 'Free cash flow over 12 months against company value'], roe: ['Return on equity', 'share'], upside: ['Analyst upside', 'move', 'Average analyst target against the price'],
  yield: ['Yield', 'share'], payout: ['Paid out', 'share', 'Share of earnings paid as dividends'], raises: ['Raises in a row', 'count', 'Years. 25 means 25 or more'], no_cut: ['Years without a cut', 'count', '25 means 25 or more'], growth5: ['Dividend growth', 'move', 'A year, over five years'],
  covered: ['Covered', 'times', 'Operating cash flow against dividends paid, 12 months'], kind: ['Type', 'text'], sales_growth: ['Sales growth', 'move', 'Last quarter against a year earlier'], eps_ahead: ['Next-year earnings', 'move', 'Analysts, next year against this year'],
  a5: ['5d', 'move', 'Price against its 5-day average'], a10: ['10d', 'move', 'Price against its 10-day average'], a20: ['20d', 'move', 'Price against its 20-day average'], a30: ['30d', 'move', 'Price against its 30-day average'],
  a60: ['60d', 'move', 'Price against its 60-day average'], a90: ['90d', 'move', 'Price against its 90-day average'], a180: ['180d', 'move', 'Price against its 180-day average'], a252: ['1Y', 'move', 'Price against its one-year average'],
  t_score: ['Up of 10', 'count', 'How many of ten trend readings point up'], t_rsi: ['RSI', 'count', '14 days. Under 30 is oversold, over 70 overbought'], t_macd: ['MACD', 'move', 'MACD above or below its signal line, as a share of the price'], t_stoch: ['Stochastic', 'count', '%K, 14 days. Under 20 is oversold, over 80 overbought'],
  t_band: ['Band', 'number', 'Place between the Bollinger bands: 0 is the lower, 1 the upper'], t_adx: ['ADX', 'count', 'Trend strength, up or down. Over 25 is a strong trend'], t_mfi: ['Money flow', 'count', 'Money Flow Index. Under 20 is oversold, over 80 overbought'], t_cmf: ['Buying', 'signed', 'Chaikin money flow, 20 days: above zero means closes near the highs on heavy trading'], t_vwap: ['vs VWAP', 'move', 'Price against the average price paid over 20 days'],
  eps_growth_q: ['Earnings growth', 'move', 'Last quarter against a year earlier'], eps_growth_prev: ['Quarter before', 'move'], beats: ['Beats of 4', 'count'], short_float: ['Sold short', 'share', 'Share of the freely traded stock'],
}
const GREEN_LOW = new Set(['pe_vs', 'pe_next_vs', 'ev_ebitda_vs', 'ps_vs'])

function cell(key: string, v: number | string | null | undefined) {
  if (v == null) return <span className="text-gray-300">—</span>
  if (typeof v === 'string') return <span className="text-gray-700">{v}</span>
  const kind = COLUMNS[key]?.[1] ?? 'number'
  if (kind === 'signed') return <span className={v >= 0 ? 'text-emerald-700' : 'text-red-700'}>{v >= 0 ? '+' : ''}{v.toFixed(2)}</span>
  if (kind === 'move') return <span className={(GREEN_LOW.has(key) ? v <= 0 : v >= 0) ? 'text-emerald-700' : 'text-red-700'}>{signedPct(v, Math.abs(v) >= 1 ? 0 : 1)}</span>
  return <span className="text-gray-700">{kind === 'share' ? `${(v * 100).toFixed(1)}%` : kind === 'usd' ? usd(v, 2) : kind === 'cap' ? mktcap(v) : kind === 'count' ? v.toFixed(0) : kind === 'times' ? `${v.toFixed(1)}x` : v.toFixed(1)}</span>
}

function BuiltIn({ d }: { d: ScreensResponse }) {
  const groups = [...new Set(d.screens.map((x) => x.group))]
  const [group, setGroup] = useState(groups[0])
  const [id, setId] = useState(d.screens[0].id)
  const [sort, setSort] = useState<{ key: string; down: boolean } | null>(null)
  const inGroup = d.screens.filter((x) => x.group === group)
  const s = inGroup.find((x) => x.id === id) ?? inGroup[0]
  const cols = ['close', ...(s.columns.includes('cap') ? [] : ['cap']), ...s.columns]
  const tickers = useMemo(() => {
    if (!sort) return s.tickers
    const v = (t: string) => d.rows[t]?.[sort.key]
    return [...s.tickers].sort((a, b) => {
      const x = v(a), y = v(b)
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1
      return (typeof x === 'string' ? x.localeCompare(String(y)) : x - Number(y)) * (sort.down ? -1 : 1)
    })
  }, [s, sort, d])
  const pick = (x: BuiltInScreen) => (
    <button key={x.id} type="button" aria-pressed={x.id === s.id} onClick={() => { setId(x.id); setSort(null) }}
      className={`flex w-full items-baseline justify-between gap-2 rounded-lg px-3 py-1.5 text-left text-sm ${x.id === s.id ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-700 hover:bg-gray-50'}`}>{x.name}<span className="tnum text-xs text-gray-400">{x.count}</span></button>
  )
  return (
    <div className="grid items-start gap-5 lg:grid-cols-[250px_minmax(0,1fr)]">
      <Card className="p-3">
        <div className="mb-3 flex rounded-lg border border-gray-200 p-0.5 text-xs">{groups.map((g) => <button key={g} type="button" aria-pressed={g === group} onClick={() => { setGroup(g); setSort(null) }} className={`flex-1 rounded-md px-2 py-1 ${g === group ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{g}</button>)}</div>
        <div className="px-3 pb-1 text-xs font-semibold text-emerald-800">To buy</div>{inGroup.filter((x) => x.side === 'buy').map(pick)}
        <div className="mt-3 px-3 pb-1 text-xs font-semibold text-red-800">To short</div>{inGroup.filter((x) => x.side === 'short').map(pick)}
      </Card>
      <Card className="min-w-0">
        <div className="p-5 pb-3">
          <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-semibold text-gray-900">{s.name}</h2><Badge tone={s.side === 'buy' ? 'green' : 'red'}>{s.count} stocks</Badge></div>
          <p className="mt-1 max-w-3xl text-sm text-gray-600">{s.rule}</p>
          {s.tested && <p className="mt-2 max-w-3xl rounded-lg bg-gray-50 px-3 py-2 text-sm text-gray-700"><span className="font-medium">Tested 2014 to 2026:</span> {s.tested}</p>}
          {s.group !== 'Ideas' && <p className="mt-2 text-xs text-gray-500">{s.group === 'Averages' ? 'The columns show how far the price is above or below each average.' : 'Point at a column heading to see what the reading means.'}</p>}
        </div>
        {s.tickers.length === 0 ? <div className="px-5 pb-5 text-sm text-gray-500">No stock passes today.</div> : (
          <div className="overflow-x-auto">
            <table className="tnum w-full text-[13px]">
              <thead><tr className="text-right text-xs text-gray-500">
                <th className="py-2 pl-5 pr-2 text-left font-medium">Stock</th>
                {cols.map((k) => (
                  <th key={k} className="px-2 align-bottom font-medium" title={COLUMNS[k]?.[2]} aria-sort={sort?.key === k ? (sort.down ? 'descending' : 'ascending') : undefined}>
                    <button type="button" className="hover:text-indigo-700" onClick={() => setSort(sort?.key === k ? (sort.down ? { key: k, down: false } : null) : { key: k, down: true })}>{COLUMNS[k]?.[0] ?? k}{sort?.key === k ? (sort.down ? ' ↓' : ' ↑') : ''}</button>
                  </th>))}
                <th className="pl-2 pr-5 font-medium" title="How many of all the screens this stock is on">Screens</th>
              </tr></thead>
              <tbody>{tickers.map((t) => { const r = d.rows[t]; return (
                <tr key={t} className="border-t border-gray-100 text-right">
                  <td className="max-w-[220px] py-2 pl-5 pr-2 text-left"><Link to={`/research?ticker=${t}`} className="font-semibold text-indigo-700 hover:underline">{t}</Link><div className="truncate text-xs text-gray-500" title={`${r.name}, ${r.industry}`}>{String(r.name ?? '').split(' - ')[0]}, {r.industry}</div></td>
                  {cols.map((k) => <td key={k} className="whitespace-nowrap px-2">{cell(k, r[k])}</td>)}
                  <td className="pl-2 pr-5 text-gray-700">{r.screens}</td>
                </tr>) })}</tbody>
            </table>
          </div>
        )}
        <p className="px-5 py-3 text-xs text-gray-500">{s.count > s.tickers.length && `The best ${s.tickers.length} of ${s.count}. `}Best match first. Click a heading to sort. A dash means the figure is not known or does not apply, such as company value ratios for banks.</p>
      </Card>
    </div>
  )
}

export default function Screener() {
  const { data, loading, error } = useAsync(() => api.screens(), [])
  const [own, setOwn] = useState(false)
  const day = data?.available ? new Date(`${data.as_of}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' }) : ''
  return (
    <div>
      <PageHeader title="Screener" subtitle={data?.available ? `${data.stocks.toLocaleString()} stocks after ${day}'s close. Filters to find ideas, not tested signals.` : 'Filters to find ideas'}>
        <div className="flex rounded-lg border border-gray-200 bg-white p-0.5 text-sm">{([[false, 'Built-in screens'], [true, 'Build your own']] as [boolean, string][]).map(([v, l]) => <button key={l} type="button" aria-pressed={own === v} onClick={() => setOwn(v)} className={`rounded-md px-3 py-1 ${own === v ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{l}</button>)}</div>
      </PageHeader>
      {own ? <Custom /> : <>
        {loading && <Spinner label="Loading screens…" />}
        {error && <ErrorBanner message={error} />}
        {data && !data.available && <Empty message="The screens are built after the next evening run." />}
        {data?.available && data.with_facts < data.stocks * 0.9 && <div role="note" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">Company figures are loaded for {data.with_facts.toLocaleString()} of {data.stocks.toLocaleString()} stocks so far. Value, dividend and earnings screens cover only those.</div>}
        {data?.available && <BuiltIn d={data} />}
      </>}
    </div>
  )
}
