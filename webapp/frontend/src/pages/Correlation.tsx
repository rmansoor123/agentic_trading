import { Fragment, useState } from 'react'
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from '../components/ui'
import { api, type Correlation as Data, type CorrelationRow, type EtfRow, type IndexId, type StretchedPair } from '../lib/api'
import { pct, tone } from '../lib/macro'
import { useAsync } from '../lib/useAsync'

const IDS: IndexId[] = ['SPY', 'QQQ', 'IWM']
const time = (iso: string) => new Date(iso).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const shade = (v: number) => (v >= 0.8 ? 'bg-indigo-200 text-indigo-950' : v >= 0.6 ? 'bg-indigo-100 text-indigo-900' : v >= 0.4 ? 'bg-indigo-50 text-indigo-900' : 'text-gray-700')
const signed = (v: number | null) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}`)

function History({ t }: { t: Data['together'] }) {
  const W = 640, H = 150, L = 30, B = 18
  const h = t.history
  const x = (i: number) => L + (i / (h.length - 1)) * (W - L - 6)
  const y = (v: number) => 6 + (1 - v) * (H - B - 6)
  const years = h.map((p, i) => ({ i, y: p.date.slice(0, 4) })).filter((p, k, a) => k > 0 && p.y !== a[k - 1].y)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Average correlation of industries with the S&P 500 over three years, now ${t.now.toFixed(2)}`}>
      {[0, 0.5, 1].map((v) => <g key={v}><line x1={L} x2={W - 6} y1={y(v)} y2={y(v)} className="stroke-gray-200" /><text x={L - 6} y={y(v) + 3} textAnchor="end" className="fill-gray-500 text-[10px]">{v}</text></g>)}
      {years.map((p) => <text key={p.y} x={x(p.i)} y={H - 4} textAnchor="middle" className="fill-gray-500 text-[10px]">{p.y}</text>)}
      <polyline points={h.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')} fill="none" strokeWidth={2} className="stroke-indigo-600" />
      <circle cx={x(h.length - 1)} cy={y(t.now)} r={3.5} className="fill-indigo-600" />
    </svg>
  )
}

function Table({ rows, sector }: { rows: CorrelationRow[]; sector: boolean }) {
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="tnum w-full min-w-[820px] text-[13px]">
        <thead>
          <tr className="text-xs text-gray-500"><th /><th colSpan={3} className="px-2 font-medium">Correlation</th><th colSpan={3} className="px-2 font-medium">Move for each 1% in the index</th><th colSpan={3} className="px-2 font-medium">Against the S&P 500</th></tr>
          <tr className="text-right text-xs text-gray-500"><th className="py-1 text-left font-medium">{sector ? 'Industry' : 'Sector'}</th>
            {['S&P', 'Nasdaq', 'Small'].map((n) => <th key={n} className="px-2 font-medium">{n}</th>)}{['S&P', 'Nasdaq', 'Small'].map((n) => <th key={n} className="px-2 font-medium">{n}</th>)}
            <th className="px-2 font-medium" title="Correlation over the last 63 sessions minus the year before">Change</th><th className="px-2 font-medium">3 months</th><th className="pl-2 font-medium" title="Three-month return left after taking out what the S&P 500's move explains">Its own part</th></tr>
        </thead>
        <tbody>{rows.map((r) => (
          <tr key={r.name} className="border-t border-gray-100 text-right">
            <td className="py-1.5 pr-3 text-left font-medium text-gray-800">{r.name}{sector && r.sector && <span className="ml-2 text-xs font-normal text-gray-400">{r.sector}</span>}</td>
            {IDS.map((k) => <td key={k} className={`px-2 ${shade(r.corr[k])}`}>{r.corr[k].toFixed(2)}</td>)}
            {IDS.map((k) => <td key={k} className="px-2 text-gray-700">{r.beta[k].toFixed(1)}%</td>)}
            <td className="px-2 text-gray-700">{signed(r.change)}</td><td className={`px-2 ${tone(r.ret)}`}>{pct(r.ret)}</td><td className={`pl-2 ${tone(r.own)}`}>{pct(r.own)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

const heat = (v: number | null) => (v == null ? 'text-gray-400' : v >= 0.8 ? 'bg-indigo-600 text-white' : v >= 0.6 ? 'bg-indigo-300 text-indigo-950' : v >= 0.4 ? 'bg-indigo-100 text-indigo-950' : v >= 0.2 ? 'bg-indigo-50 text-gray-700' : v > -0.2 ? 'text-gray-500' : 'bg-amber-200 text-amber-950')
const INDEX_NAME: Record<IndexId, string> = { SPY: 'S&P 500', QQQ: 'Nasdaq 100', IWM: 'Small caps' }
const LABEL: Record<string, string> = { '1D': '1 day', '5D': '5 days', '10D': '10 days', '1M': '1 month', '3M': '3 months', '6M': '6 months', '1Y': '1 year' }

function Spread({ line }: { line: (number | null)[] }) {
  const W = 300, H = 64, v = line.map((p) => Math.max(-3.5, Math.min(3.5, p ?? 0)))
  const y = (z: number) => H / 2 - (z / 3.5) * (H / 2 - 3)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Gap between the two over six months, lowest now">
      <line x1={0} x2={W} y1={y(0)} y2={y(0)} className="stroke-gray-300" /><line x1={0} x2={W} y1={y(-2)} y2={y(-2)} strokeDasharray="3 3" className="stroke-emerald-500" /><line x1={0} x2={W} y1={y(2)} y2={y(2)} strokeDasharray="3 3" className="stroke-gray-300" />
      <polyline points={v.map((z, i) => `${(i / (v.length - 1)) * (W - 4)},${y(z)}`).join(' ')} fill="none" strokeWidth={1.5} className="stroke-gray-700" /><circle cx={W - 4} cy={y(v[v.length - 1])} r={3} className="fill-emerald-600" />
    </svg>
  )
}

function Pair({ p }: { p: StretchedPair }) {
  return (
    <div className="rounded-lg border border-gray-200 p-3">
      <div className="grid grid-cols-2 gap-3 text-sm">
        <div><span className="text-xs font-semibold text-emerald-800">Buy</span> <b className="text-gray-900">{p.buy}</b><div className="text-xs text-gray-500">{p.buy_name}, <span className={tone(p.buy_month)}>{pct(p.buy_month)}</span> in a month</div></div>
        <div><span className="text-xs font-semibold text-red-800">Short</span> <b className="text-gray-900">{p.short}</b><div className="text-xs text-gray-500">{p.short_name}, <span className={tone(p.short_month)}>{pct(p.short_month)}</span> in a month</div></div>
      </div>
      <div className="mt-2"><Spread line={p.line} /></div>
      <p className="tnum mt-1 text-xs text-gray-600">{p.buy} is {p.z.toFixed(1)} times the usual gap behind {p.short}. They normally move together ({p.corr.toFixed(2)}).</p>
    </div>
  )
}

function Line({ e, idx, dates }: { e: EtfRow; idx: IndexId; dates: string[] }) {
  const W = 560, H = 140, L = 28, B = 16, h = e.line[idx]
  const x = (i: number) => L + (i / (h.length - 1)) * (W - L - 6), y = (v: number) => 6 + ((1 - v) / 1.5) * (H - B - 6)
  const pts = h.map((v, i) => (v == null ? null : `${x(i)},${y(Math.max(-0.5, v))}`)).filter(Boolean).join(' ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${e.ticker} three-month correlation with the ${INDEX_NAME[idx]} over three years`}>
      {[-0.5, 0, 0.5, 1].map((v) => <g key={v}><line x1={L} x2={W - 6} y1={y(v)} y2={y(v)} className="stroke-gray-200" /><text x={L - 5} y={y(v) + 3} textAnchor="end" className="fill-gray-500 text-[10px]">{v}</text></g>)}
      {dates.map((d, i) => (i > 0 && d.slice(0, 4) !== dates[i - 1].slice(0, 4) ? <text key={d} x={x(i)} y={H - 3} textAnchor="middle" className="fill-gray-500 text-[10px]">{d.slice(0, 4)}</text> : null))}
      <polyline points={pts} fill="none" strokeWidth={2} className="stroke-indigo-600" />
    </svg>
  )
}

function Timeline({ d }: { d: Data }) {
  const [idx, setIdx] = useState<IndexId>('SPY')
  const [open, setOpen] = useState<string | null>(null)
  const [sort, setSort] = useState<'sector' | 'high' | 'change'>('sector')
  const etfs = d.etfs ?? [], periods = d.periods ?? [], dates = etfs.find((e) => e.dates)?.dates ?? []
  const shift = (e: EtfRow) => { const c = e.corr[idx]; return c['1M'] != null && c['1Y'] != null ? c['1M'] - c['1Y'] : null }
  const rows = [...etfs].sort((a, b) => sort === 'high' ? (b.corr[idx]['1M'] ?? -2) - (a.corr[idx]['1M'] ?? -2) : sort === 'change' ? (shift(b) ?? -2) - (shift(a) ?? -2) : 0)
  const by = [...rows]
  if (sort === 'sector') by.sort((a, b) => Number(b.sector === 'Index funds') - Number(a.sector === 'Index funds') || a.sector.localeCompare(b.sector))
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-base font-semibold text-gray-900">Correlation over time, by ETF</h3>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <div className="flex rounded-lg border border-gray-200 p-0.5">{IDS.map((k) => <button key={k} type="button" aria-pressed={idx === k} onClick={() => setIdx(k)} className={`rounded-md px-3 py-1 ${idx === k ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{INDEX_NAME[k]}</button>)}</div>
          <select aria-label="Order" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} className="rounded-lg border border-gray-200 px-2 py-1.5 text-gray-700"><option value="sector">By sector</option><option value="high">Closest to the index first</option><option value="change">Moving closer first</option></select>
        </div>
      </div>
      <p className="mt-1 text-xs text-gray-500">Read across: left is now, right is the past year. Dark on the left and pale on the right means it has started moving with the index. Click a row for its chart and industries.</p>
      <div className="mt-3 overflow-x-auto">
        <table className="tnum w-full min-w-[900px] border-separate border-spacing-x-0.5 border-spacing-y-0.5 text-[13px]">
          <thead><tr className="text-xs text-gray-500"><th className="text-left font-medium">ETF</th>{periods.map((p) => <th key={p} className="w-16 font-medium">{LABEL[p] ?? p}</th>)}<th className="px-2 text-right font-medium">1-month move</th><th className="px-2 text-right font-medium" title="One-month move the S&P 500 does not explain">Its own part</th><th className="pl-2 text-left font-medium">Month against year</th></tr></thead>
          <tbody>{by.map((e, i) => { const s = shift(e); return (
            <Fragment key={e.ticker}>
              {sort === 'sector' && (i === 0 || by[i - 1].sector !== e.sector) && <tr><td colSpan={periods.length + 4} className="pt-2 text-xs font-semibold text-gray-500">{e.sector}</td></tr>}
              <tr>
                <td className="pr-2"><button type="button" aria-expanded={open === e.ticker} onClick={() => setOpen(open === e.ticker ? null : e.ticker)} className="text-left hover:text-indigo-700"><span className="mr-1 inline-block w-3 text-gray-400">{open === e.ticker ? '▾' : '▸'}</span><b className="text-gray-900">{e.ticker}</b> <span className="text-gray-600">{e.name}</span></button></td>
                {periods.map((p) => <td key={p} className={`rounded py-1 text-center ${heat(e.corr[idx][p])}`}>{e.corr[idx][p]?.toFixed(2) ?? '—'}</td>)}
                <td className={`px-2 text-right ${tone(e.moves['1M'])}`}>{pct(e.moves['1M'])}</td><td className={`px-2 text-right ${tone(e.own)}`}>{pct(e.own)}</td>
                <td className="whitespace-nowrap pl-2 text-xs">{s == null ? '' : s >= 0.3 ? <span className="font-medium text-indigo-700">moving closer {signed(s)}</span> : s <= -0.3 ? <span className="font-medium text-amber-700">breaking away {signed(s)}</span> : <span className="text-gray-400">steady</span>}</td>
              </tr>
              {open === e.ticker && <tr><td colSpan={periods.length + 4} className="rounded bg-gray-50 p-3">
                <div className="grid gap-5 lg:grid-cols-2">
                  <div><div className="text-xs font-semibold text-gray-700">Three-month correlation with the {INDEX_NAME[idx]}, last three years</div><Line e={e} idx={idx} dates={dates} /></div>
                  <div className="text-xs text-gray-700">
                    <p>Moves about <b>{e.beta?.toFixed(1) ?? '—'}%</b> for each 1% in the S&P 500 (past year). Moves most like {e.near.map((n) => `${n.ticker} (${n.corr?.toFixed(2)})`).join(', ')}.</p>
                    {e.industries.length > 0 && <><div className="mt-3 font-semibold">Industries it stands for, and how well it follows them</div>
                      <ul className="mt-1 grid gap-x-4 gap-y-0.5 sm:grid-cols-2">{e.industries.map((n) => <li key={n.name} className={n.weak ? 'text-gray-400' : ''}>{n.name} {n.fit?.toFixed(2) ?? '—'}{n.weak && ', poor match'}</li>)}</ul></>}
                  </div>
                </div></td></tr>}
            </Fragment>) })}</tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-gray-400">1, 5 and 10 days use 15-minute moves{d.minutes_day && ` up to ${d.minutes_day}`}, because one day has only one daily move. A single day is noisy, so treat it as a hint. A month and longer use daily moves. Orange means it moves against the index.</p>
    </Card>
  )
}

const PLAYBOOK: [string, string, string, string][] = [
  ['Pairs trading', 'Two funds that move together drift apart: buy the one that lagged, short the one that ran, and wait for the gap to close.', 'Hedge funds, trading desks', 'No edge. 32,000 cases since 2006: right 53% of the time, about zero on average after 1, 2 and 4 weeks.'],
  ['Stock against its ETF', 'Strip out what the sector explains. Buy a stock that fell too far behind its ETF and short the ETF, or the reverse.', 'Statistical-arbitrage funds', 'Shorts of stocks far ahead of their ETF: +0.1% in 10 days, 5 of 5 periods, but t 1.8, below our bar and much weaker since 2020. Buys: no edge.'],
  ['Residual momentum', 'Rank by the part of the move the market does not explain. Buy the strongest, short the weakest.', 'Quant equity funds', 'Right direction, not proven: +0.1% a month on each side, t 0.8.'],
  ['Breaking away', 'Follow a sector when its correlation with the market drops.', 'Discretionary macro traders', 'No edge. Following it lost slightly in both directions.'],
  ['Dispersion', 'Sell index options and buy options on its stocks when implied correlation is high compared with what stocks really do.', 'Options desks', 'Not tested: it needs years of options prices, and we have only just started saving them.'],
  ['Risk control', 'Treat positions that move together as one bet, and cut size when everything starts moving together.', 'Nearly every professional', 'This is the use that needs no forecast.'],
]

function Industries({ d }: { d: Data }) {
  const [view, setView] = useState<View>('follow')
  const by = Object.fromEntries(d.industries.map((r) => [r.name, r]))
  const rows = { follow: d.industries.slice(0, 15), apart: d.industries.slice(-15).reverse(), broke: d.broke_away.map((n) => by[n]), joined: d.joined.map((n) => by[n]), all: d.industries }[view]
  return (
    <Card className="p-4"><details>
      <summary className="cursor-pointer text-base font-semibold text-gray-900">All {d.industries.length} industries and sectors, from our own indexes</summary>
      <Table rows={d.sectors} sector={false} />
      <div className="mt-5 flex w-fit max-w-full flex-wrap rounded-lg border border-gray-200 p-0.5 text-sm">{(Object.keys(VIEWS) as View[]).map((k) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)} className={`rounded-md px-3 py-1 ${view === k ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{VIEWS[k]}</button>)}</div>
      {rows.length ? <Table rows={rows} sector /> : <p className="mt-3 text-sm text-gray-500">None right now.</p>}
      <p className="mt-2 text-xs text-gray-400">Daily moves over the last 63 sessions. Every stock in an industry counts the same. We tested on 2000 to 2026 whether these correlations say what comes next, and nothing passed.</p>
    </details></Card>
  )
}

const VIEWS = { follow: 'Follow the market most', apart: 'Go their own way', broke: 'Breaking away', joined: 'Moving closer', all: 'All' } as const
type View = keyof typeof VIEWS

function Names({ rows, none }: { rows: EtfRow[]; none: string }) {
  if (!rows.length) return <p className="mt-1 text-sm text-gray-500">{none}</p>
  return <ul className="mt-1 space-y-0.5 text-sm text-gray-700">{rows.map((e) => <li key={e.ticker}><b>{e.ticker}</b> {e.name} <span className="tnum text-xs text-gray-500">{e.corr.SPY['1Y']?.toFixed(2)} → {e.corr.SPY['1M']?.toFixed(2)}, <span className={tone(e.own)}>{pct(e.own)}</span> of its own</span></li>)}</ul>
}

export default function Correlation() {
  const { data, loading, error } = useAsync(() => api.morning(), [])
  if (loading) return <Spinner label="Loading correlations…" />
  if (error) return <ErrorBanner message={error} />
  const d = data?.correlation
  const header = <PageHeader title="Index correlation" subtitle="What moves with the market, what has stopped, and the pairs that have drifted apart." />
  if (!d) return <div>{header}<Card className="p-4"><p className="text-sm text-gray-500">This page has not been built yet. The next morning run retries it.</p></Card></div>
  const etfs = d.etfs ?? [], pairs = d.pairs ?? [], p = d.together.percentile, m = d.implied
  const closer = etfs.filter((e) => e.state === 'closer').sort((a, b) => (b.change ?? 0) - (a.change ?? 0)), away = etfs.filter((e) => e.state === 'away').sort((a, b) => (a.change ?? 0) - (b.change ?? 0))
  return (
    <div className="space-y-4">
      {header}
      <Card className="p-5">
        <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-semibold text-gray-900">Pairs that have drifted apart</h2>
          {d.failed_at && <Badge tone="amber">refresh failed, showing {time(d.generated_at)} PT</Badge>}<Badge tone="amber">ideas, not a proven edge</Badge></div>
        <p className="mt-1 text-sm text-gray-700">Each has a buy and a short, so the market's direction matters less. In our test this kind of trade made money 53% of the time, and the average trade made nothing. Take one only if you have a reason of your own.</p>
        {pairs.length ? <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">{pairs.map((x) => <Pair key={x.buy + x.short} p={x} />)}</div> : <p className="mt-3 text-sm text-gray-500">No pair is stretched right now.</p>}
        {pairs.length > 0 && <p className="mt-2 text-xs text-gray-400">Line: the buy against the short over six months. The middle is normal, the green dashes mark twice the usual gap.</p>}
      </Card>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card className="p-4">
          <h3 className="text-base font-semibold text-gray-900">What changed this month</h3>
          <div className="mt-2 grid gap-4 sm:grid-cols-2">
            <div><div className="text-xs font-semibold text-indigo-800">Now moving with the S&P 500</div><Names rows={closer} none="None." /></div>
            <div><div className="text-xs font-semibold text-amber-800">Breaking away from it</div><Names rows={away} none="None right now." /></div>
          </div>
          <p className="mt-3 text-xs text-gray-500">One-year correlation, then one-month. When a sector starts moving with the market it no longer spreads your risk. "Of its own" is the month's move the S&P 500 does not explain.</p>
        </Card>
        <Card className="p-4">
          <h3 className="text-base font-semibold text-gray-900">Is it one market or many?</h3>
          <p className="mt-1 text-sm text-gray-700">The average industry's correlation with the S&P 500 is <b className="tnum">{d.together.now.toFixed(2)}</b>{p != null && `, ${p >= 0.8 ? 'unusually tight' : p <= 0.2 ? 'unusually loose' : 'normal'} for the past three years`}.</p>
          <History t={d.together} />
          {m && <p className="mt-2 text-sm text-gray-700">Options price a correlation of <b className="tnum">{m.now.toFixed(1)}</b> among the largest S&P 500 stocks over three months (middle value since {m.since}: {m.median.toFixed(0)}). {m.percentile <= 0.2 ? 'That is near the low end: traders expect stocks to go their own way. If they start moving together instead, the index can swing more than options now expect.' : m.percentile >= 0.8 ? 'That is near the high end: traders expect everything to move together.' : 'That is in the normal range.'}</p>}
        </Card>
      </div>

      {etfs.length > 0 && <Timeline d={d} />}

      <Card className="p-4">
        <h3 className="text-base font-semibold text-gray-900">How professionals use correlation, and what our tests say</h3>
        <div className="overflow-x-auto"><table className="mt-2 w-full min-w-[760px] text-sm">
          <thead><tr className="text-left text-xs text-gray-500"><th className="py-1 pr-4 font-medium">Strategy</th><th className="pr-4 font-medium">How it works</th><th className="pr-4 font-medium">Who uses it</th><th className="font-medium">On our data</th></tr></thead>
          <tbody>{PLAYBOOK.map(([a, b, c, e]) => <tr key={a} className="border-t border-gray-100 align-top text-gray-700"><td className="py-2 pr-4 font-medium text-gray-900">{a}</td><td className="py-2 pr-4">{b}</td><td className="py-2 pr-4 text-gray-500">{c}</td><td className="py-2">{e}</td></tr>)}</tbody>
        </table></div>
      </Card>
      <Industries d={d} />
      <p className="text-xs text-gray-400">Closing prices of {d.date}, built {time(d.generated_at)} PT.</p>
    </div>
  )
}
