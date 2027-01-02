import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Rulebook, type StrategyNow, type StrategyRule, type StrategySignals, type SystemStrategy, type TradedResult } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd } from '../lib/format'
import { Badge, Card, Spinner, ErrorBanner, Empty } from './ui'

const year = String(new Date().getFullYear())
const day = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString('en-US', d.slice(0, 4) === year ? { month: 'short', day: 'numeric' } : { month: 'short', day: 'numeric', year: 'numeric' })
const round1 = (v: number) => Math.round(v * 10) / 10 || 0
const pc = (v: number | null | undefined) => (v == null ? '—' : `${round1(v) > 0 ? '+' : ''}${round1(v).toFixed(1)}%`)
const pt = (v: number | null | undefined) => (v == null ? '—' : `${round1(v) > 0 ? '+' : ''}${round1(v).toFixed(1)}`)
const col = (v: number | null | undefined) => (v == null || round1(v) === 0 ? 'text-gray-700' : v > 0 ? 'text-emerald-700' : 'text-red-700')
const money = (v: number | null | undefined) => (v == null ? '—' : usd(v))
const SIDE = { buy: 'Buy', short: 'Short' } as const
export const VERDICT: Record<string, [string, 'green' | 'amber' | 'red' | 'gray' | 'indigo']> = { 'under validation': ['Under validation', 'indigo'], promising: ['Ahead, may be luck', 'amber'], inconclusive: ['Inconclusive', 'amber'], rejected: ['Rejected in this version', 'red'], restricted: ['Cannot be judged: data missing', 'gray'], few: ['Too few trades', 'gray'] }
export const resultOf = (b: Rulebook, n: number, side: string) => b.results.traded.find((r) => r.n === n && r.side === side)
/** Strategies that run elsewhere or share a rule: where to look. */
const ELSEWHERE: Record<number, { same?: number; text: string }> = {
  40: { text: 'This is the Daily Book. It ranks every stock each evening; its list is on the tab "Leads today".' },
  101: { same: 37, text: 'Same rule as number 37, Quality investing.' },
  102: { same: 95, text: 'Same rule as number 95, Residual momentum.' },
}

const NEEDS: Record<string, string> = { insiders: 'insider purchases', news: 'news tone', earnings: 'earnings dates', 'short interest': 'short interest', statements: 'company statements', industry: 'industries' }
/** What a record means, in words. */
export function says(r: TradedResult, side: 'buy' | 'short', needs: string[]): string {
  const base = round1(r.net - r.ex), own = round1(r.net)
  const first = `${own > 0 ? 'It made' : own < 0 ? 'It lost' : 'It came out at'} ${Math.abs(own).toFixed(1)}% a trade on average after costs.`
  const other = `${side === 'buy' ? 'Buying' : 'Shorting'} the average stock over the same days ${base >= 0 ? 'made' : 'lost'} ${Math.abs(base).toFixed(1)}%.`
  const why = r.grade === 'restricted' ? `No verdict: the ${needs.map((k) => NEEDS[k] ?? k).join(' and ')} of companies that no longer trade are missing, so this record is too kind.`
    : r.grade === 'under validation' ? 'It was ahead in both halves, at double costs, and by more than luck explains even among all rules tried. It still needs years nobody has looked at.'
      : r.grade === 'promising' ? 'It was ahead in both halves and at double costs. With so many rules tried, one this good can still be luck, so it is not proven.'
        : r.grade === 'rejected' ? 'Even at the top of the likely range, the choice of stocks adds less than half a point a trade.'
          : `The results swing too much to say whether the choice of stocks helps. The true lead is likely between ${pt(r.low)} and ${pt(r.high)} points a trade, and this test only finds leads of ${r.need.toFixed(1)} or more reliably. That does not make it unprofitable.`
  return `${first} ${other} ${why}`
}

function Record({ r, side, needs }: { r: TradedResult | undefined; side: 'buy' | 'short'; needs: string[] }) {
  if (!r) return <p className="mt-2 text-sm text-gray-700">Too few finished trades for a fair record.</p>
  const main: [string, string, string?][] = [['Return a trade, after costs', pc(r.net), col(r.net)], ['Likely range', `${pc(r.net_low)} to ${pc(r.net_high)}`], ['Against the average stock, points', pt(r.ex), col(r.ex)], ['Likely range', `${pt(r.low)} to ${pt(r.high)}`], ['Against the S&P 500, points', pt(r.spy), col(r.spy)],
    [`First half, before ${r.cut}`, pt(r.early), col(r.early)], [`Second half, from ${r.cut}`, pt(r.late), col(r.late)], ['At double costs, points', pt(r.double_cost), col(r.double_cost)], ['Trades', r.trades.toLocaleString()], ['Gained', `${Math.round(r.win)}%`]]
  return <><p className="mt-2 text-sm text-gray-700">{says(r, side, needs)}</p>
    <dl className="tnum mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-5">{main.map(([k, v, c], i) => <div key={k + i}><dt className="text-xs text-gray-500">{k}</dt><dd className={`font-medium ${c ?? 'text-gray-900'}`}>{v}</dd></div>)}</dl></>
}

function Stocks({ rows, d, pick }: { rows: StrategyNow[]; d: StrategySignals; pick: (t: string) => void }) {
  const [more, setMore] = useState(10)
  if (!rows.length) return <p className="mt-3 text-sm text-gray-600">No stock fits this rule now.</p>
  const fresh = rows.filter((x) => x.new).length, levels = rows.some((x) => x.stop != null || x.target != null)
  return (
    <div className="mt-4 overflow-x-auto">
      <p className="text-sm font-medium text-gray-900">{fresh ? `${fresh} new after the last close, ` : 'None new after the last close, '}{rows.length - fresh} still running</p>
      <table className="tnum mt-1 w-full text-sm"><thead><tr className="text-xs text-gray-500"><th className="py-1 text-left font-medium">Stock</th><th className="px-2 text-right font-medium">Price</th><th className="px-2 text-right font-medium">Get in</th>{levels && <><th className="px-2 text-right font-medium">Stop</th><th className="px-2 text-right font-medium">Target</th></>}<th className="px-2 text-right font-medium">Out by</th><th className="pl-2 text-right font-medium">So far</th></tr></thead>
        <tbody>{rows.slice(0, more).map((x) => { const s = d.stocks[x.t]
          return <tr key={x.t} className="border-t border-gray-100"><td className="max-w-40 truncate py-1.5"><button onClick={() => pick(x.t)} className="font-semibold text-gray-900 hover:text-indigo-700">{x.t}</button> <span className="text-xs text-gray-500">{s?.name}</span>{s?.held && <span className="text-xs text-amber-800"> price held, likely a takeover</span>}</td>
            <td className="px-2 text-right">{money(s?.p)}</td><td className="whitespace-nowrap px-2 text-right">{x.new ? <b className="font-medium text-gray-900">{day(x.entry)} open</b> : day(x.entry)}</td>{levels && <><td className="px-2 text-right">{money(x.stop)}</td><td className="px-2 text-right">{money(x.target)}</td></>}
            <td className="whitespace-nowrap px-2 text-right">{day(x.out)}</td><td className={`pl-2 text-right ${col(x.so_far == null ? null : x.so_far * 100)}`}>{x.so_far == null ? '—' : pc(x.so_far * 100)}</td></tr> })}</tbody></table>
      {rows.length > more && <button onClick={() => setMore(more + 40)} className="mt-2 text-sm font-medium text-indigo-700">Show more ({rows.length - more} left)</button>}
    </div>
  )
}

function Side({ r, d, b, pick }: { r: StrategyRule; d: StrategySignals; b: Rulebook; pick: (t: string) => void }) {
  const record = resultOf(b, r.n, r.side), [label, tone] = VERDICT[record?.grade ?? 'few'], needs = b.results.coverage.find((c) => c.n === r.n)?.needs ?? []
  return (
    <Card className="p-5"><h3 className="flex flex-wrap items-center gap-2 text-base font-semibold text-gray-900"><Badge tone={r.side === 'buy' ? 'green' : 'red'}>{SIDE[r.side]}</Badge>{r.name}<span className="text-sm font-normal text-gray-500">Baseline test:</span><Badge tone={tone}>{label}</Badge></h3>
      <p className="mt-2 text-sm text-gray-900">{r.rule}</p>
      <Record r={record} side={r.side} needs={needs} />
      <Stocks key={r.n + r.side} rows={r.now} d={d} pick={pick} /></Card>
  )
}

function One({ s, d, b, pick }: { s: SystemStrategy; d: StrategySignals; b: Rulebook; pick: (t: string) => void }) {
  const link = ELSEWHERE[s.n], n = link?.same ?? s.n, sides = d.rules.filter((r) => r.n === n), whole = d.market.filter((m) => m.n === n), rules = d.hypotheses.filter((h) => h.n === n && h.rule)
  return (
    <div className="space-y-4">
      <Card className="p-5"><h2 className="text-lg font-semibold text-gray-900">{s.n}. {s.name} <span className="ml-1 text-sm font-normal text-gray-500">{s.family}</span></h2>
        <dl className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 text-sm text-gray-700 md:grid-cols-[11rem_1fr]">
          {([['From your notes: get in', s.entry], ['Get out, or wrong if', s.exit], ['When it fits', b.when[s.when]], ['Where it stands', s.note]] as const).map(([k, v]) => <div key={k} className="contents"><dt className="text-gray-500">{k}</dt><dd>{v}</dd></div>)}</dl>
        {link && <p className="mt-2 text-sm font-medium text-gray-900">{link.text}</p>}
        {!link && !sides.length && !whole.length && !rules.length && <p className="mt-2 text-sm font-medium text-gray-900">{s.status === 'missing' || s.status === 'hypothesis' ? 'It does not run here yet. The line above says what it needs.' : 'It was tested another way and gives no daily list here. The line above has the result.'}</p>}</Card>
      {rules.length > 0 && <Card className="p-5"><h3 className="flex items-center gap-2 text-base font-semibold text-gray-900">Rule for daily data <Badge>Hypothesis</Badge></h3>
        <dl className="mt-2 space-y-2 text-sm text-gray-900">{rules.map((h) => <div key={h.side}><dt className="inline"><Badge tone={h.side === 'buy' ? 'green' : 'red'}>{SIDE[h.side]}</Badge></dt> <dd className="inline">{h.rule}</dd></div>)}</dl>
        <p className="mt-2 text-sm text-gray-600">It was run once on 2014 to 2026 before new tests were paused. That result is set aside, not used here. It shows no stocks until it is tested with the improved method.</p></Card>}
      {sides.length === 1 && <p className="text-sm text-gray-600">This idea only has a {sides[0].side === 'buy' ? 'buy' : 'short'} side.</p>}
      {sides.map((r) => <Side key={r.n + r.side} r={r} d={d} b={b} pick={pick} />)}
      {whole.map((m) => (
        <Card key={m.name} className="p-5"><h3 className="flex flex-wrap items-center gap-2 text-base font-semibold text-gray-900">About the whole market <Badge tone={m.on ? (m.side === 'for' ? 'green' : 'red') : 'gray'}>{m.on ? 'True today' : 'Not true today'}</Badge>{m.record && <Badge tone={VERDICT[m.record.grade][1]}>{VERDICT[m.record.grade][0]}</Badge>}</h3>
          <p className="mt-2 text-sm text-gray-900">{m.name}. The idea says this argues {m.side} owning stocks.</p>
          {m.record && <p className="tnum mt-2 text-sm text-gray-700">Since {m.record.since.slice(0, 4)} it was true on {Math.round(m.record.share)}% of days. The S&amp;P 500 then moved {pc(m.record.on)} on average over the next 21 trading days, against {pc(m.record.off)} on the other days (t {m.record.t?.toFixed(1) ?? '—'}).</p>}</Card>))}
    </div>
  )
}

function Ticker({ t, b, pick }: { t: string; b: Rulebook; pick: (n: number) => void }) {
  const { data: d, loading, error } = useAsync(() => api.strategyTicker(t), [t]), [open, setOpen] = useState<string | null>(null)
  if (loading) return <Spinner label={`Loading ${t}…`} />
  if (error) return <ErrorBanner message={error} />
  if (!d?.available || !d.known) return <Empty message={`No strategy has ever traded ${t}. It may be misspelled, or trade under $20M a day.`} />
  const now = d.rows.filter((r) => r.now), ups = now.filter((r) => r.side === 'buy'), downs = now.filter((r) => r.side === 'short')
  const name = (n: number) => b.strategies.find((s) => s.n === n)?.name
  const list = (rows: typeof now) => rows.length ? <ul className="tnum mt-1 space-y-1 text-sm">{rows.map((r) => <li key={r.n}><button onClick={() => pick(r.n)} className="font-medium text-gray-900 hover:text-indigo-700">{r.n}. {name(r.n)}</button> <Badge tone={VERDICT[r.grade][1]}>{VERDICT[r.grade][0]}</Badge> <span className="text-gray-600">{r.now!.new ? `new, in at the ${day(r.now!.entry)} open` : `in since ${day(r.now!.entry)}, ${pc(r.now!.so_far! * 100)} so far`}, out by {day(r.now!.out)}{r.now!.stop != null && `, stop ${usd(r.now!.stop)}`}</span></li>)}</ul> : <p className="mt-1 text-sm text-gray-600">None.</p>
  return (
    <div className="space-y-4">
      <Card className="p-5"><h2 className="text-lg font-semibold text-gray-900">{t} <span className="ml-1 text-sm font-normal text-gray-500">{d.stock?.name}{d.stock?.industry && `, ${d.stock.industry}`}</span></h2>
        <p className="mt-1 text-sm text-gray-700">After the close of {day(d.as_of)}, {ups.length} {ups.length === 1 ? 'strategy says' : 'strategies say'} buy and {downs.length} {downs.length === 1 ? 'says' : 'say'} short. Counting them is not a signal: many share the same idea, and the label shows how each did on all stocks. <Link to={`/research?ticker=${t}`} className="font-medium text-indigo-700">Open research on {t}</Link></p>
        <div className="mt-4 grid grid-cols-1 gap-5 lg:grid-cols-2"><div><h3 className="text-sm font-semibold text-emerald-700">Buy</h3>{list(ups)}</div><div><h3 className="text-sm font-semibold text-red-700">Short</h3>{list(downs)}</div></div></Card>
      <Card className="overflow-x-auto p-5"><h2 className="text-base font-semibold text-gray-900">Past trades in {t} since {d.first.slice(0, 4)}</h2>
        <p className="mb-2 mt-1 text-sm text-gray-600">A handful of trades in one stock is mostly luck. The last column shows the baseline test on all stocks. Select a row for its latest trades.</p>
        <table className="tnum w-full min-w-[640px] text-sm"><thead><tr className="text-xs text-gray-500"><th className="py-1 text-left font-medium">Strategy</th><th className="px-2 text-right font-medium">Trades</th><th className="px-2 text-right font-medium">Average</th><th className="px-2 text-right font-medium">Gained</th><th className="px-2 text-right font-medium">Against average stock, points</th><th className="pl-2 text-right font-medium">On all stocks</th></tr></thead>
          <tbody>{d.rows.filter((r) => r.past?.trades).map((r) => { const k = `${r.n}${r.side}`, p = r.past!
            return [<tr key={k} className="border-t border-gray-100"><td className="py-1.5"><button aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)} className="text-left font-medium text-gray-900 hover:text-indigo-700">{r.n}. {name(r.n)}</button> <Badge tone={r.side === 'buy' ? 'green' : 'red'}>{SIDE[r.side]}</Badge></td><td className="px-2 text-right">{p.trades}</td><td className={`px-2 text-right font-medium ${col(p.avg)}`}>{pc(p.avg)}</td><td className="px-2 text-right">{p.win}%</td><td className={`px-2 text-right ${col(p.ex)}`}>{pt(p.ex)}</td><td className="pl-2 text-right"><Badge tone={VERDICT[r.grade][1]}>{VERDICT[r.grade][0]}</Badge></td></tr>,
              open === k && <tr key={`${k}o`}><td colSpan={6} className="bg-gray-50 px-3 py-2 text-gray-700">Latest: {p.list.map((x, i) => <span key={i} className="mr-4 inline-block whitespace-nowrap">{x.entry && day(x.entry)} to {x.state === 'open' ? 'now' : day(x.exit)} <b className={`font-medium ${col(x.r)}`}>{pc(x.r)}</b></span>)}</td></tr>] })}</tbody></table></Card>
    </div>
  )
}

export function Strategies({ b }: { b: Rulebook }) {
  const { data: d, loading, error } = useAsync(() => api.strategySignals(), []), [n, setN] = useState(22), [typed, setTyped] = useState(''), [ticker, setTicker] = useState('')
  if (loading) return <Spinner label="Loading every strategy…" />
  if (error) return <ErrorBanner message={error} />
  if (!d?.available) return <Empty message="Not built yet. It is made every evening after the market data." />
  const field = 'rounded-md border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-900'
  const runs = new Set([...d.rules.map((r) => r.n), ...d.market.map((m) => m.n), ...Object.keys(ELSEWHERE).map(Number)]), s = b.strategies.find((x) => x.n === n)!
  const strategy = (k: number) => { setN(k); setTicker(''); setTyped('') }, stock = (t: string) => { setTicker(t.trim().toUpperCase()); setTyped(t.trim().toUpperCase()) }
  const count = (g: string) => d.rules.filter((r) => (resultOf(b, r.n, r.side)?.grade ?? 'few') === g).length
  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-700">{runs.size} of the {b.strategies.length} strategies run every evening. {new Set(d.hypotheses.map((h) => h.n)).size} more have a written daily rule waiting for a test, and the rest say what they need. Every record below is a baseline test of one plain version, not a final judgement: of {d.rules.length} buy and short rules, {count('promising')} {count('promising') === 1 ? 'is' : 'are'} ahead but may be luck, {count('inconclusive')} are inconclusive, {count('rejected')} are rejected in this version and {count('restricted')} cannot be judged. So these are lists to study, not leads.</p>
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="text-gray-600">Strategy<br /><select className={`${field} max-w-xs`} value={n} onChange={(e) => strategy(Number(e.target.value))}>{b.families.map((f) => <optgroup key={f} label={f}>{b.strategies.filter((x) => x.family === f).map((x) => <option key={x.n} value={x.n}>{x.n}. {x.name}{runs.has(x.n) ? '' : ' (no daily list)'}</option>)}</optgroup>)}</select></label>
        <form onSubmit={(e) => { e.preventDefault(); if (typed.trim()) stock(typed) }} className="flex items-end gap-2"><label className="text-gray-600">Or one stock<br /><input className={`${field} w-28 uppercase`} value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="PANW" /></label><button className="rounded-md bg-indigo-600 px-3 py-1.5 font-medium text-white">Show</button></form>
        {ticker && <button onClick={() => strategy(n)} className="py-1.5 font-medium text-indigo-700">Back to the strategy</button>}
      </div>
      {ticker ? <Ticker key={ticker} t={ticker} b={b} pick={strategy} /> : <One key={n} s={s} d={d} b={b} pick={stock} />}
      <p className="text-xs text-gray-500">Decided on a close and entered at the next open; stops and targets fill during the day; costs are paid. The average stock is held over exactly the same time. Prices of {day(d.as_of)}.</p>
    </div>
  )
}
