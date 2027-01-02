import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Rulebook, type SystemGroup, type SystemLead, type PlanSide, type SystemResponse, type SystemRule, type SystemStrategy, type Win } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct, mktcap } from '../lib/format'
import { Badge, Card, PageHeader, Spinner, ErrorBanner, Empty } from '../components/ui'
import { Spark } from '../components/StockBits'
import { Waves } from '../components/Waves'
import { Strategies, VERDICT } from '../components/Strategies'

const WINS: Win[] = ['1M', '2M', '3M', '6M', '12M']
const day = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
const tone = (n: number | null | undefined) => (n == null ? 'text-gray-500' : n >= 0 ? 'text-emerald-700' : 'text-red-700')
const GRADE: Record<string, [string, string]> = {
  '3': ['Strong up', 'bg-emerald-600 text-white'], '2': ['Medium up', 'bg-emerald-200 text-emerald-900'], '1': ['Weak up', 'bg-emerald-50 text-emerald-800'], '0': ['No trend', 'bg-gray-50 text-gray-500'],
  '-1': ['Weak down', 'bg-red-50 text-red-800'], '-2': ['Medium down', 'bg-red-200 text-red-900'], '-3': ['Strong down', 'bg-red-600 text-white'],
}
const STAGE: Record<string, string> = {
  emerging: 'strong for a month or two, not yet over a year', established: 'moving the same way over one, three and six months', stretched: 'established, and moved twice its normal month in the last one',
  resting: 'strong over six months, pausing this month', fading: 'the long trend is there, but three months have stopped following', 'short-lived': 'only the last month is moving',
}

function Grade({ g, r }: { g: number | null; r: number | null }) {
  const [label, cls] = g == null ? ['Too new', 'bg-white text-gray-400'] : GRADE[String(g)]
  return <span title={label} aria-label={`${label}, ${r == null ? 'no return' : signedPct(r, 0)}`} className={`tnum inline-block w-16 rounded px-1.5 py-0.5 text-right text-xs font-medium ${cls}`}>{r == null ? '—' : signedPct(r, 0)}</span>
}

function Rule({ r, children }: { r: SystemRule; children?: React.ReactNode }) {
  return (
    <Card className="mb-4 p-5 text-sm text-gray-700">
      <p>{r.idea}</p>
      <ol className="mt-3 list-decimal space-y-1 pl-5">{r.rules.map((x) => <li key={x}>{x}</li>)}</ol>
      <p className="mt-3"><span className="font-medium text-gray-900">Record.</span> {r.record}</p>
      {children}
      <p className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-amber-900">{r.warning}</p>
    </Card>
  )
}

function Lead({ x }: { x: SystemLead }) {
  const buy = x.side === 'buy', wait = x.state === 'waiting'
  return (
    <Card className="flex flex-col p-5">
      <div id={`${x.strategy}-${x.ticker}`} className="flex scroll-mt-4 items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Link to={`/research?ticker=${x.ticker}`} className="text-lg font-semibold text-gray-900 hover:text-indigo-700">{x.ticker}</Link>
            <Badge tone={wait ? 'gray' : buy ? 'green' : 'red'}>{wait ? 'Waiting' : buy ? 'Buy' : 'Short'}</Badge>
          </div>
          <div className="truncate text-sm text-gray-600" title={x.name}>{x.name}</div>
          <div className="text-xs text-gray-500">{x.industry ?? 'Industry unknown'}{x.market_cap ? `, ${mktcap(x.market_cap)}` : ''}</div>
        </div>
        <Spark values={x.chart} tone={buy ? '#047857' : '#dc2626'} />
      </div>
      <p className="tnum mt-3 text-sm text-gray-900">
        {x.strategy === 'dip'
          ? wait ? <>Closed at {usd(x.close, 2)}. Becomes a buy after a close above <b>{usd(x.trigger ?? 0, 2)}</b>.</> : <>Buy at the next open (last close {usd(x.close, 2)}). Sell at the close on <b>{x.exit_date && day(x.exit_date)}</b>.</>
          : x.strategy === 'sector' ? wait ? <>Closed at {usd(x.close, 2)}. On the watch list until every check is met.</> : <>Buy at the next open (last close {usd(x.close, 2)}). Sell at the close on <b>{x.exit_date && day(x.exit_date)}</b>.</>
          : x.strategy === 'jump' ? <>Short at the next open (last close {usd(x.close, 2)}). Buy back at the close on <b>{x.exit_date && day(x.exit_date)}</b>.</>
          : <>{buy ? 'Buy' : 'Short'} at the next open (last close {usd(x.close, 2)}). Close it when it drops off the list. Score <b>{x.score}</b> of 100.</>}
      </p>
      <div className="mt-3 grid grid-cols-5 gap-1 text-center">
        {WINS.map((w) => <div key={w}><div className="text-xs text-gray-500">{w}</div><Grade g={x.grades[w]} r={x.returns[w]} /></div>)}
      </div>
      {x.stage[0] !== 'none' && <p className="mt-2 text-xs text-gray-600">Trend: {x.stage[1]} {x.stage[0]}, {STAGE[x.stage[1]]}.{x.steady != null && ` Ahead of the S&P on ${Math.round(x.steady * 100)}% of the last 63 days.`}</p>}
      {x.checks && (
        <table className="mt-3 w-full text-xs">
          <thead><tr className="text-gray-500"><th className="pb-1 text-left font-medium">Check</th><th className="pb-1 text-left font-medium">Now</th><th className="pb-1 text-left font-medium">Needs</th></tr></thead>
          <tbody>{x.checks.map((c) => (
            <tr key={c.label} className="border-t border-gray-100 align-top">
              <td className="py-1 pr-2 text-gray-900"><span className={c.ok ? 'text-emerald-700' : 'text-amber-700'} aria-label={c.ok ? 'met' : 'not met'}>{c.ok ? '✓' : '○'}</span> {c.label}</td>
              <td className="tnum py-1 pr-2 text-gray-700">{c.value}</td><td className="py-1 text-gray-500">{c.need}</td>
            </tr>))}</tbody>
        </table>)}
      {x.signals && (
        <table className="mt-3 w-full text-xs">
          <thead><tr className="text-gray-500"><th className="pb-1 text-left font-medium">Signal</th><th className="pb-1 text-left font-medium">Now</th><th className="pb-1 text-right font-medium">Score</th></tr></thead>
          <tbody>{x.signals.map((s) => (
            <tr key={s.label} className="border-t border-gray-100 align-top">
              <td className="py-1 pr-2 text-gray-900">{s.label}</td><td className="tnum py-1 pr-2 text-gray-700">{s.value}</td>
              <td className={`tnum py-1 text-right font-medium ${s.ok == null ? 'text-gray-400' : s.ok ? (buy ? 'text-emerald-700' : 'text-red-700') : 'text-gray-500'}`}>{s.score ?? '—'}</td>
            </tr>))}</tbody>
        </table>)}
      {x.against.length > 0 && <div className="mt-3 text-xs text-gray-700"><div className="font-medium text-gray-900">Against it</div><ul className="list-disc space-y-0.5 pl-4">{x.against.map((a) => <li key={a}>{a}</li>)}</ul></div>}
      <p className="mt-auto pt-3 text-xs text-gray-500">{x.report_date ? `Next earnings ${day(x.report_date)}.` : 'No earnings date known yet.'}{x.quarter && ` Company figures: quarter to ${day(x.quarter)}, filed ${day(x.filed ?? x.quarter)}.`}</p>
    </Card>
  )
}

function AtAGlance({ d }: { d: SystemResponse }) {
  const side = (s: 'buy' | 'short') => [...d.dips.filter((x) => x.state === 'triggered'), ...d.sector.filter((x) => x.state === 'triggered').slice(0, 10), ...d.jumps, ...d.book].filter((x) => x.side === s)
  return (
    <div className="mb-8 grid grid-cols-1 gap-4 lg:grid-cols-2">{(['buy', 'short'] as const).map((s) => (
      <Card key={s} className="overflow-x-auto p-5"><h2 className="mb-2 text-base font-semibold text-gray-900">{s === 'buy' ? 'Buys' : 'Shorts'}</h2>
        <table className="w-full text-sm"><tbody>{side(s).map((x) => (
          <tr key={x.strategy + x.ticker} className="border-t border-gray-100"><td className="py-1.5 pr-2"><a href={`#${x.strategy}-${x.ticker}`} className="font-semibold text-gray-900 hover:text-indigo-700">{x.ticker}</a></td>
            <td className="max-w-40 truncate py-1.5 pr-2 text-gray-600" title={x.name}>{x.name}</td><td className="tnum py-1.5 pr-2 text-right text-gray-900">{usd(x.close, 2)}</td>
            <td className="whitespace-nowrap py-1.5 pr-2 text-gray-600">{{ dip: 'Leader dip', sector: 'Sector leaders', jump: 'Jump fade', book: 'Daily Book' }[x.strategy]}</td><td className={`whitespace-nowrap py-1.5 text-right ${x.against.length ? 'text-amber-800' : 'text-gray-500'}`}>{x.against.length ? `${x.against.length} against` : 'none against'}</td></tr>))}</tbody></table></Card>))}
    </div>
  )
}

function Live({ s }: { s: PlanSide }) {
  return <p className="mt-2"><span className="font-medium text-gray-900">Live.</span> {s.ret == null ? s.waiting ? `Followed from its first pick. ${s.waiting} waiting for the open.` : 'No picks yet; each one is followed from the start.' : `${s.closed ? `${s.closed} finished` : `${s.open} open`}, average ${signedPct(s.ret)}, ${signedPct(s.vs_spy ?? 0)} against the S&P.`}</p>
}

function SectorList({ d }: { d: SystemResponse }) {
  const [all, setAll] = useState(false), live = d.sector.some((x) => x.state === 'triggered')
  const missing = [...(d.month_end ? [] : ['it is not the last trading day of the month']), ...(d.market.up ? [] : ['the S&P 500 is below its 200-day average'])]
  return (
    <>
      <p className="mb-2 text-sm text-gray-700">{live ? <><b className="font-medium text-gray-900">{d.sector.length} buys today.</b> The past record is for buying all of them in equal amounts.</> : <><b className="font-medium text-gray-900">Watch list, no buys today:</b> {missing.join(', and ')}.</>} Strongest first; select a stock for its checks.</p>
      <div className="space-y-2">{(all ? d.sector : d.sector.slice(0, 10)).map((x) => (
        <details key={x.ticker} className="rounded-xl bg-white px-5 py-3 text-sm shadow-[0_1px_3px_rgba(0,0,0,0.1)]"><summary className="cursor-pointer text-gray-700"><b className="font-semibold text-gray-900">{x.ticker}</b> {x.name}, {x.industry}: <span className="tnum">{signedPct(x.returns['6M'] ?? 0, 0)} in six months, {usd(x.close, 2)}</span></summary><div className="mt-3 max-w-xl"><Lead x={x} /></div></details>))}</div>
      {d.sector.length > 10 && <button onClick={() => setAll(!all)} className="mt-3 text-sm font-medium text-indigo-700">{all ? 'Show ten' : `Show all ${d.sector.length}`}</button>}
    </>
  )
}

function Leads({ d }: { d: SystemResponse }) {
  const fired = d.dips.filter((x) => x.state === 'triggered'), waiting = d.dips.filter((x) => x.state === 'waiting'), live = d.book_live
  const grid = 'grid grid-cols-1 items-start gap-4 lg:grid-cols-2'
  const h3 = 'mb-2 mt-5 text-sm font-semibold text-gray-900'
  return (
    <>
      <p className="mb-5 text-sm text-gray-600">For the open on {day(d.trade_date)}. Practice only. Four strategies make leads; every check that put a stock here is on its card. Select a ticker to jump to it.</p>
      <AtAGlance d={d} />
      <section className="mb-10">
        <h2 className="mb-3 text-lg font-semibold text-gray-900">Leader dip: buys</h2>
        <Rule r={d.rulebook.rules.dip}>
          <Live s={d.summary.dip} />
        </Rule>
        <h3 className={h3}>Triggered ({fired.length})</h3>
        {fired.length ? <div className={grid}>{fired.map((x) => <Lead key={x.ticker} x={x} />)}</div> : <p className="text-sm text-gray-600">None today. No trade is a valid answer.</p>}
        <h3 className={h3}>Waiting to turn up ({waiting.length}), closest first</h3>
        <div className="space-y-2">{waiting.map((x) => (
          <details key={x.ticker} className="rounded-xl bg-white px-5 py-3 text-sm shadow-[0_1px_3px_rgba(0,0,0,0.1)]"><summary className="cursor-pointer text-gray-700"><b className="font-semibold text-gray-900">{x.ticker}</b> {x.name}: <span className="tnum">a buy after a close above <b>{usd(x.trigger ?? 0, 2)}</b>, {signedPct((x.trigger ?? x.close) / x.close - 1)} from {usd(x.close, 2)}</span></summary><div className="mt-3 max-w-xl"><Lead x={x} /></div></details>))}</div>
      </section>
      <section className="mb-10">
        <h2 className="mb-3 text-lg font-semibold text-gray-900">Jump fade: shorts</h2>
        <Rule r={d.rulebook.rules.jump}><Live s={d.summary.jump} /></Rule>
        <h3 className={h3}>Triggered ({d.jumps.length})</h3>
        {d.jump_note ? <p className="text-sm text-amber-800">{d.jump_note}</p> : d.jumps.length ? <div className={grid}>{d.jumps.map((x) => <Lead key={x.ticker} x={x} />)}</div> : <p className="text-sm text-gray-600">None today.</p>}
      </section>
      <section className="mb-10">
        <h2 className="mb-3 text-lg font-semibold text-gray-900">Sector leaders: buys</h2>
        <Rule r={d.rulebook.rules.sector}><Live s={d.summary.sector} /></Rule>
        <SectorList d={d} />
      </section>
      <section>
        <h2 className="mb-3 text-lg font-semibold text-gray-900">Daily Book: buys and shorts</h2>
        <Rule r={d.rulebook.rules.book}>
          {live.days > 0 && live.first && live.last && <p className="mt-2"><span className="font-medium text-gray-900">Live.</span> {live.days} days from {day(live.first)} to {day(live.last)}: {signedPct(live.cumulative ?? 0)}, S&amp;P {signedPct(live.spy_cumulative ?? 0)}. Too short to judge.</p>}
        </Rule>
        {d.book_note && <p className="text-sm text-amber-800">{d.book_note}</p>}
        {(['buy', 'short'] as const).map((s) => (
          <div key={s}><h3 className={h3}>{s === 'buy' ? 'Its five strongest buys' : 'Its five strongest shorts'}</h3>
            <p className="mb-2 text-xs text-gray-500">{s === 'buy' ? 'A score near 100 argues for buying.' : 'A score near 0 argues for shorting.'}</p>
            <div className={grid}>{d.book.filter((x) => x.side === s).map((x) => <Lead key={x.ticker} x={x} />)}</div></div>))}
        {d.passed_over.length > 0 && <p className="mt-4 text-sm text-gray-600">Left out because the price has hardly moved for two weeks, most likely an agreed takeover: {d.passed_over.map((x) => x.ticker).join(', ')}.</p>}
      </section>
    </>
  )
}

function Groups({ rows, pick, picked }: { rows: SystemGroup[]; pick: (g: SystemGroup) => void; picked: string }) {
  return (
    <table className="w-full min-w-[720px] text-sm">
      <thead className="sticky top-0 bg-white"><tr className="text-xs text-gray-500"><th className="py-2 pl-5 text-left font-medium">Industry or theme</th><th className="px-2 text-right font-medium">Stocks</th>{WINS.map((w) => <th key={w} className="px-2 text-right font-medium">{w}</th>)}</tr></thead>
      <tbody>{rows.map((g) => (
        <tr key={g.kind + g.name} className={`border-t border-gray-100 ${picked === g.kind + g.name ? 'bg-indigo-50' : ''}`}>
          <td className="py-1.5 pl-5"><button onClick={() => pick(g)} className="text-left font-medium text-gray-900 hover:text-indigo-700">{g.name}</button>{g.kind === 'theme' && <span className="ml-2 text-xs text-gray-500">theme</span>}</td>
          <td className="tnum px-2 text-right text-gray-600">{g.n}</td>
          {WINS.map((w) => { const x = g.windows[w], down = x.down > x.up, s = down ? x.down : x.up
            return <td key={w} className="tnum whitespace-nowrap px-2 text-right"><span className={x.wave === 'up' ? 'font-semibold text-emerald-700' : x.wave === 'down' ? 'font-semibold text-red-700' : 'text-gray-500'}>{s ? `${Math.round(s * 100)}% ${down ? 'down' : 'up'}` : '—'}</span><span className="ml-1.5 text-xs text-gray-500">{x.ret == null ? '' : signedPct(x.ret, 0)}</span></td> })}
        </tr>))}</tbody>
    </table>
  )
}

function Trending({ d }: { d: SystemResponse }) {
  const [side, setSide] = useState<'up' | 'down'>('up'), [stage, setStage] = useState('all'), [group, setGroup] = useState<SystemGroup | null>(null), [co, setCo] = useState('all'), [find, setFind] = useState(''), [win, setWin] = useState<Win>('3M'), [more, setMore] = useState(60)
  const groups = useMemo(() => [...d.groups].sort((a, b) => (b.windows[win].up - b.windows[win].down - (a.windows[win].up - a.windows[win].down)) * (side === 'up' ? 1 : -1)), [d, win, side])
  const rows = useMemo(() => {
    const s = side === 'up' ? 1 : -1, k = WINS.indexOf(win), q = find.trim().toUpperCase()
    return d.stocks.filter((x) => (q ? x.t.startsWith(q) || x.n.toUpperCase().includes(q) : (x.g[k] ?? 0) * s >= 2 && (stage === 'all' || (x.s[0] === side && x.s[1] === stage)) && (co === 'all' || x.co === co)) && (!group || (group.members ? group.members.includes(x.t) : x.i === group.name)))
      .sort((a, b) => s * ((b.g[k] ?? 0) - (a.g[k] ?? 0)) || s * ((b.r[k] ?? 0) - (a.r[k] ?? 0)))
  }, [d, side, stage, co, find, group, win])
  const select = 'rounded-md border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-900'
  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-3 text-sm">
        <label className="text-gray-600">Direction<br /><select className={select} value={side} onChange={(e) => setSide(e.target.value as 'up' | 'down')}><option value="up">Up</option><option value="down">Down</option></select></label>
        <label className="text-gray-600">Window<br /><select className={select} value={win} onChange={(e) => setWin(e.target.value as Win)}>{WINS.map((w) => <option key={w}>{w}</option>)}</select></label>
        <label className="text-gray-600">Trend age<br /><select className={select} value={stage} onChange={(e) => setStage(e.target.value)}><option value="all">Any</option>{Object.keys(STAGE).map((s) => <option key={s} value={s}>{s[0].toUpperCase() + s.slice(1)}</option>)}</select></label>
        <label className="text-gray-600">Company<br /><select className={select} value={co} onChange={(e) => setCo(e.target.value)}><option value="all">Any</option><option value="growing">Growing</option><option value="shrinking">Shrinking</option></select></label>
        <label className="text-gray-600">Find a stock<br /><input className={select} value={find} onChange={(e) => setFind(e.target.value)} placeholder="NVDA" /></label>
      </div>
      {stage !== 'all' && <p className="mb-3 text-sm text-gray-600">{stage[0].toUpperCase() + stage.slice(1)}: {STAGE[stage]}.</p>}
      <Card className="mb-6"><h2 className="px-5 pt-4 text-base font-semibold text-gray-900">Industries and themes, {win} {side} first</h2>
        <p className="px-5 pb-2 text-sm text-gray-600">Share of the group's stocks in a strong trend, then the middle stock's return. Coloured when it moves as a wave: at least a third of the group. Select a name to see its stocks below.</p>
        <div className="max-h-96 overflow-auto"><Groups rows={groups} pick={(g) => setGroup(group === g ? null : g)} picked={group ? group.kind + group.name : ''} /></div></Card>
      <Card><div className="flex flex-wrap items-baseline justify-between gap-2 px-5 pt-4"><h2 className="text-base font-semibold text-gray-900">{group ? group.name : 'Stocks'}: {rows.length} {find ? 'found' : `in a medium or strong ${win} trend ${side}`}</h2>{group && <button onClick={() => setGroup(null)} className="text-sm font-medium text-indigo-700">Show all groups</button>}</div>
        <p className="px-5 pb-2 text-sm text-gray-600">Returns, coloured by trend: the darker, the stronger. Prices of $5 and more, with $20M or more traded a day.</p>
        <div className="overflow-x-auto"><table className="w-full min-w-[820px] text-sm">
          <thead><tr className="text-xs text-gray-500"><th className="py-2 pl-5 text-left font-medium">Stock</th>{WINS.map((w) => <th key={w} className="px-1 text-right font-medium">{w}</th>)}<th className="px-3 text-left font-medium">Trend age</th><th className="px-3 text-left font-medium">Company</th><th className="pr-5 text-right font-medium">Days ahead of S&amp;P</th></tr></thead>
          <tbody>{rows.slice(0, more).map((x) => (
            <tr key={x.t} className="border-t border-gray-100">
              <td className="py-1.5 pl-5"><Link to={`/research?ticker=${x.t}`} className="font-semibold text-gray-900 hover:text-indigo-700">{x.t}</Link><span className="ml-2 text-xs text-gray-600">{x.n.length > 26 ? `${x.n.slice(0, 25)}…` : x.n}</span>{x.p && <span className="ml-2" title="Its price has hardly moved for two weeks"><Badge tone="amber">likely takeover</Badge></span>}</td>
              {WINS.map((w, i) => <td key={w} className="px-1 text-right"><Grade g={x.g[i]} r={x.r[i]} /></td>)}
              <td className="px-3 text-gray-700">{x.s[0] === 'none' ? '—' : `${x.s[1][0].toUpperCase()}${x.s[1].slice(1)} ${x.s[0]}`}</td><td className="px-3 text-gray-700">{x.co === 'unknown' ? 'Not known' : x.co[0].toUpperCase() + x.co.slice(1)}</td>
              <td className="tnum pr-5 text-right text-gray-700">{x.d == null ? '—' : `${Math.round(x.d * 100)}%`}</td>
            </tr>))}</tbody>
        </table></div>
        {rows.length > more && <div className="px-5 py-3"><button onClick={() => setMore(more + 100)} className="text-sm font-medium text-indigo-700">Show 100 more</button></div>}
        {!rows.length && <p className="px-5 py-4 text-sm text-gray-600">No stock fits these choices.</p>}</Card>
    </>
  )
}

const STATE = { lead: ['Decides leads', 'green'], shown: ['Shown, decides nothing', 'indigo'], next: ['Being added', 'amber'], missing: ['Missing data', 'gray'] } as const
function Signals({ b }: { b: Rulebook }) {
  const groups = [...new Set(b.signals.map((s) => s.group))]
  return (
    <Card className="overflow-x-auto p-5">
      <p className="mb-3 text-sm text-gray-600">Everything the system reads, and whether it already decides a lead.</p>
      <table className="w-full min-w-[680px] text-sm"><thead><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">Signal</th><th className="pb-2 text-left font-medium">What it tells</th><th className="pb-2 text-left font-medium">Read from</th><th className="pb-2 text-left font-medium">Use</th></tr></thead>
        {groups.map((g) => <tbody key={g}><tr><th colSpan={4} className="pb-1 pt-4 text-left text-sm font-semibold text-gray-900">{g}</th></tr>
          {b.signals.filter((s) => s.group === g).map((s) => <tr key={s.name} className="border-t border-gray-100 align-top"><td className="py-2 pr-3 font-medium text-gray-900">{s.name}</td><td className="py-2 pr-3 text-gray-700">{s.tells}</td><td className="py-2 pr-3 text-gray-600">{s.source}</td><td className="whitespace-nowrap py-2"><Badge tone={STATE[s.state][1]}>{STATE[s.state][0]}</Badge></td></tr>)}</tbody>)}
      </table>
    </Card>
  )
}

const TONE: Record<string, 'green' | 'amber' | 'indigo' | 'gray' | 'red'> = { hypothesis: 'gray', research_candidate: 'indigo', conditional: 'indigo', promising: 'amber', under_validation: 'indigo', historical: 'green', forward: 'green', rejected: 'red', inconclusive: 'amber', suspended: 'gray', missing: 'gray' }
function Strategy({ s, b }: { s: SystemStrategy; b: Rulebook }) {
  return (
    <details className="py-2"><summary className="cursor-pointer text-gray-600"><span className="tnum mr-1 text-xs text-gray-500">{s.n}</span> <span className="mr-2 font-medium text-gray-900">{s.name}</span><Badge tone={TONE[s.status]}>{b.status[s.status]}</Badge> <span className="block pl-4 pt-1 md:inline md:pl-1">{s.note}</span></summary>
      <dl className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 pl-4 text-gray-700 md:grid-cols-[9rem_1fr]">
        {([['When it fits', b.when[s.when]], ['Get in', s.entry], ['Get out, or wrong if', s.exit], ['Why it could work', s.why]] as const).map(([k, v]) => <div key={k} className="contents"><dt className="text-gray-500">{k}</dt><dd>{v}</dd></div>)}
      </dl></details>
  )
}

function Traders({ b, tags }: { b: Rulebook; tags: string[] }) {
  const [family, setFamily] = useState('all'), [status, setStatus] = useState('all'), [fit, setFit] = useState(false)
  const select = 'rounded-md border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-900'
  const list = b.strategies.filter((s) => (family === 'all' || s.family === family) && (status === 'all' || s.status === status) && (!fit || tags.includes(s.when)))
  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-600">Your 100 strategies and three of mine, by the trader who uses them. Select one to see when it fits, how it gets in and out, and why it could work.</p>
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="text-gray-600">Family<br /><select className={select} value={family} onChange={(e) => setFamily(e.target.value)}><option value="all">All</option>{b.families.map((f) => <option key={f}>{f}</option>)}</select></label>
        <label className="text-gray-600">Where it stands<br /><select className={select} value={status} onChange={(e) => setStatus(e.target.value)}><option value="all">All</option>{Object.entries(b.status).filter(([k]) => b.strategies.some((s) => s.status === k)).map(([k, v]) => <option key={k} value={k}>{v} ({b.strategies.filter((s) => s.status === k).length})</option>)}</select></label>
        {tags.length > 0 && <label className="flex items-center gap-2 py-1.5 text-gray-700"><input type="checkbox" checked={fit} onChange={(e) => setFit(e.target.checked)} />Only what fits today's market</label>}
        <span className="py-1.5 text-gray-600">{list.length} shown</span>
      </div>
      {b.personas.filter((p) => list.some((s) => s.persona === p.key)).map((p) => (
        <Card key={p.key} className="p-5">
          <h2 className="text-base font-semibold text-gray-900">{p.name} <span className="ml-1 text-sm font-normal text-gray-500">{p.hold}</span></h2>
          <p className="mt-1 text-sm text-gray-700">{p.edge}. {p.live.length ? <b className="font-medium text-emerald-700">Making leads: {p.live.join(', ')}.</b> : p.next.length ? <b className="font-medium text-amber-800">No leads yet. Research candidates: {p.next.join(', ')}.</b> : <b className="font-medium text-gray-900">No leads yet.</b>}</p>
          <p className="mt-1 text-xs text-gray-500">Data here: {p.have}.{p.lack && ` Missing: ${p.lack}.`}</p>
          <div className="mt-3 divide-y divide-gray-100 text-sm">{list.filter((s) => s.persona === p.key).map((s) => <Strategy key={s.n} s={s} b={b} />)}</div>
        </Card>))}
      {!list.length && <p className="text-sm text-gray-600">No strategy fits these choices.</p>}
    </div>
  )
}

function Traded({ b }: { b: Rulebook }) {
  const [side, setSide] = useState<'all' | 'buy' | 'short'>('all'), [open, setOpen] = useState<string | null>(null), all = b.results.traded, n = (g: string) => all.filter((r) => r.grade === g).length
  const pc = (v: number | null | undefined) => (v == null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(1)}%`), pt = (v: number | null | undefined) => { if (v == null) return '—'; const r = Math.round(v * 10) / 10; return r === 0 ? '0.0' : `${r > 0 ? '+' : ''}${r.toFixed(1)}` }
  const col = (v: number | null) => tone(v == null || Math.abs(v) < 0.05 ? null : v), th = 'px-1.5 pb-2 text-right font-medium', td = 'tnum whitespace-nowrap px-1.5 py-1.5 text-right'
  const luck = (p: number) => (p >= 0.995 ? '100%' : p < 0.01 ? 'under 1%' : `${Math.round(p * 100)}%`)
  const say = (k: number, one: string, many: string) => `${k} ${k === 1 ? one : many}`
  return (
    <Card className="overflow-x-auto p-5">
      <h2 className="text-base font-semibold text-gray-900">Every rule, tested as it would really trade</h2>
      <p className="mt-1 text-sm text-gray-700">2014 to 2026, with companies that have since failed or been bought, bought at the next open, stops filled during the day, and costs paid. Of {all.length} buy and short rules, {say(n('under validation'), 'is', 'are')} under validation, {say(n('promising'), 'is', 'are')} ahead but may be luck, {n('inconclusive')} inconclusive, {n('rejected')} rejected in this version, and {n('restricted')} cannot be judged because data on dead companies is missing. {all.filter((r) => r.net > 0).length} made money after costs.</p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-gray-700">
        <li><b className="font-medium text-gray-900">Inconclusive</b> does not mean unprofitable: the test cannot tell. "Finds leads from" is the smallest true lead it catches four times in five.</li>
        <li><b className="font-medium text-gray-900">Ahead, may be luck</b> does not mean proven: {b.results.tried} rule versions have been tried, and the best of so many always looks good. Counting all of them, {all.some((r) => r.p_all < 0.05) ? "the ones under validation still stand out" : "none stands out yet"}.</li>
      </ul>
      <div className="my-3 flex gap-2 text-sm">{(['all', 'buy', 'short'] as const).map((s) => <button key={s} onClick={() => setSide(s)} aria-pressed={side === s} className={`rounded-md px-3 py-1 font-medium ${side === s ? 'bg-indigo-50 text-indigo-700' : 'text-gray-600 hover:bg-gray-100'}`}>{{ all: 'All', buy: 'Buys', short: 'Shorts' }[s]}</button>)}</div>
      <table className="w-full min-w-[900px] text-sm">
        <thead><tr className="align-bottom text-xs text-gray-500"><th className="pb-2 text-left font-medium">Strategy</th><th className={th}>Tested from</th><th className={th}>Trades</th><th className={th}>Return a trade after costs</th><th className={th}>Against average stock, points</th><th className={th}>Likely range</th><th className={th}>Finds leads from</th><th className={th}>Chance of luck, on its own</th><th className={th}>Result</th></tr></thead>
        <tbody>{all.filter((r) => side === 'all' || r.side === side).map((r) => { const k = `${r.n}${r.side}`
          return [<tr key={k} className="border-t border-gray-100"><td className="py-1.5 pr-2 text-gray-900"><button aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)} className="text-left hover:text-indigo-700"><span className="tnum mr-1 text-xs text-gray-500">{r.n}</span> {r.name}</button> <Badge tone={r.side === 'buy' ? 'green' : 'red'}>{r.side === 'buy' ? 'Buy' : 'Short'}</Badge></td>
            <td className={td}>{r.since ?? '—'}</td><td className={td}>{r.trades.toLocaleString()}</td><td className={`${td} font-medium ${col(r.net)}`}>{pc(r.net)}</td><td className={`${td} ${col(r.ex)}`}>{pt(r.ex)}</td><td className={td}>{pt(r.low)} to {pt(r.high)}</td><td className={td}>{r.need.toFixed(1)}</td><td className={td}>{luck(r.p)}</td><td className={td}><Badge tone={VERDICT[r.grade][1]}>{VERDICT[r.grade][0].replace(' in this version', '').replace(': data missing', '')}</Badge></td></tr>,
            open === k && <tr key={`${k}o`}><td colSpan={9} className="bg-gray-50 px-3 py-3"><dl className="tnum grid grid-cols-2 gap-x-4 gap-y-2 text-sm md:grid-cols-5">{([
              ['Before costs', pc(r.gross)], ['Costs', `${r.cost.toFixed(2)}%`], ['Return, likely range', `${pc(r.net_low)} to ${pc(r.net_high)}`], ['Gained', `${Math.round(r.win)}%`], ['Worst trade', `${Math.round(r.worst)}%`],
              [`Lead before ${r.cut}`, pt(r.early)], [`Lead from ${r.cut}`, pt(r.late)], ['Lead at half costs', pt(r.half_cost)], ['Lead at double costs', pt(r.double_cost)], ['Lead if bought a session later, at the close', pt(r.with_close)],
              ['Traded only after good years', r.walk.years ? `${r.walk.right} of ${r.walk.years} years ahead, ${pt(r.walk.ex)}` : 'never'], ['Lead with sure filing dates only', pt(r.with_known)], ['In companies now gone', r.dead.toLocaleString()], [`Chance of luck, counting all ${b.results.tried} tried`, luck(r.p_all)], ['Still open at the end', r.open.toLocaleString()], ['Ended, too recent to count', r.recent.toLocaleString()]] as const).map(([a, v]) => <div key={a}><dt className="text-xs text-gray-500">{a}</dt><dd className="font-medium text-gray-900">{v}</dd></div>)}</dl></td></tr>] })}</tbody>
      </table>
      <p className="mt-3 text-xs text-gray-500">Select a strategy for its costs, halves and year-by-year check. Costs are assumptions: 0.07% to 0.22% each way, and 1% a year to borrow for shorts. A short can lose more than 100%.</p>
    </Card>
  )
}

const USE = { yes: ['Yes', 'green'], 'with care': ['With care', 'amber'], no: ['No', 'red'] } as const
function Coverage({ b }: { b: Rulebook }) {
  const rows = b.results.coverage, periods = [...new Set(rows.map((r) => r.period))], sets = [...new Map(rows.map((r) => [r.needs.join(', '), r])).keys()]
  return (
    <Card className="overflow-x-auto p-5">
      <h2 className="text-base font-semibold text-gray-900">Which years can be tested</h2>
      <p className="mt-1 text-sm text-gray-700">How much of what could be traded has the data a strategy needs, and in brackets the same for companies that no longer trade. A strategy is only judged on years marked Yes or With care.</p>
      <table className="mt-3 w-full min-w-[760px] text-sm"><thead><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">Needs, besides prices</th><th className="pb-2 text-left font-medium">Strategies</th>{periods.map((p) => <th key={p} className="px-2 pb-2 text-left font-medium">{p}</th>)}</tr></thead>
        <tbody>{sets.map((k) => { const mine = rows.filter((r) => r.needs.join(', ') === k), n = mine[0].n
          return <tr key={k} className="border-t border-gray-100 align-top"><td className="py-2 pr-2 text-gray-900">{k ? k[0].toUpperCase() + k.slice(1) : 'Nothing more'}</td><td className="tnum py-2 pr-2 text-gray-700">{[...new Set(mine.map((r) => r.n))].join(', ')}</td>{periods.map((p) => { const r = mine.find((x) => x.n === n && x.period === p); return <td key={p} className="tnum whitespace-nowrap px-2 py-2">{r && <><Badge tone={USE[r.use][1]}>{USE[r.use][0]}</Badge> <span className="text-gray-600">{Math.round(r.all * 100)}% ({r.dead == null ? '—' : `${Math.round(r.dead * 100)}%`})</span></>}</td> })}</tr> })}</tbody></table>
    </Card>
  )
}

function Results({ b }: { b: Rulebook }) {
  const [side, setSide] = useState<'all' | 'buy' | 'short'>('all'), [first, setFirst] = useState(false), rows = first ? b.results.first_run : b.results.rows
  const pc = (v: number | null) => (v == null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(1)}%`),
    pt = (v: number | null) => { if (v == null) return '—'; const r = Math.round(v * 10) / 10; return r === 0 ? '0.0' : `${r > 0 ? '+' : ''}${r.toFixed(1)}` }
  const col = (v: number | null) => tone(v == null || Math.abs(v) < 0.05 ? null : v)
  const th = 'px-1.5 pb-2 text-right font-medium', td = 'tnum whitespace-nowrap px-1.5 py-1.5 text-right'
  return (
    <Card className="overflow-x-auto p-5">
      <p className="text-sm text-gray-700">{new Set(b.results.rows.map((r) => r.n)).size} strategies, one plain rule each, fixed before the test: liquid stocks, 2014 to 2026, bought or shorted at the next close. These are <b className="font-medium text-gray-900">baseline tests</b>, a starting point to improve on, not a final judgement. Of {b.results.rows.length} buy and short rules, {b.results.rows.filter((r) => r.grade === 'inconclusive').length} are inconclusive and {b.results.rows.filter((r) => r.grade === 'rejected').length} are rejected in this version.</p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-gray-700">
        <li><b className="font-medium text-gray-900">Inconclusive:</b> a real lead of half a point a trade or more could be hidden in the swings. "Lead needed" shows how large it would have to be to stand out.</li>
        <li><b className="font-medium text-gray-900">Rejected in this version:</b> a lead of half a point a trade over the average stock is ruled out. It can still make money, but hardly more than the average stock.</li>
      </ul>
      <p className="mt-2 text-sm text-gray-700">{first ? 'This is the first run, unchanged. It skipped many monthly renewals and compared with an average stock that was rebalanced daily.' : 'The measuring was corrected after the first run: monthly picks are renewed, and the average stock is bought the same day and held as long.'} The two best price rules were once tried on 2003 to 2013: both shrank to 0.2 points ahead, and the short lost money.</p>
      <div className="my-3 flex gap-2 text-sm">{(['all', 'buy', 'short'] as const).map((s) => <button key={s} onClick={() => setSide(s)} aria-pressed={side === s} className={`rounded-md px-3 py-1 font-medium ${side === s ? 'bg-indigo-50 text-indigo-700' : 'text-gray-600 hover:bg-gray-100'}`}>{{ all: 'All', buy: 'Buys', short: 'Shorts' }[s]}</button>)}<button onClick={() => setFirst(!first)} className="ml-auto font-medium text-indigo-700">{first ? 'Show the corrected run' : 'Show the first run'}</button></div>
      <table className="w-full min-w-[900px] text-sm">
        <thead><tr className="align-bottom text-xs text-gray-500"><th className="pb-2 text-left font-medium">Strategy</th><th className={th}>Trades</th><th className={th}>Days held</th><th className={th}>Return a trade</th><th className={th}>Gained</th><th className={th}>Average gain</th><th className={th}>Average loss</th><th className={th}>Worst month</th><th className={th}>Against S&amp;P, points</th>{!first && <th className={th}>Against average stock</th>}<th className={th}>{first ? 'Against average stock, ' : 'Same, '}2014–20</th><th className={th}>2021–26</th>{!first && <th className={th}>Lead needed</th>}<th className={th}>t</th>{!first && <th className={th}>Baseline test</th>}</tr></thead>
        <tbody>{rows.filter((r) => side === 'all' || r.side === side).map((r) => (
          <tr key={r.name + r.side} className="border-t border-gray-100"><td className="py-1.5 pr-2 text-gray-900"><span className="tnum mr-1 text-xs text-gray-500">{r.n}</span> {r.name} <Badge tone={r.side === 'buy' ? 'green' : 'red'}>{r.side === 'buy' ? 'Buy' : 'Short'}</Badge></td>
            <td className={td}>{r.trades.toLocaleString()}</td><td className={td}>{r.hold}</td><td className={`${td} font-medium ${tone(r.avg)}`}>{pc(r.avg)}</td><td className={td}>{Math.round(r.win)}%</td><td className={td}>{pc(r.avg_win)}</td><td className={td}>{pc(r.avg_loss)}</td><td className={td}>{pc(r.worst_month)}</td>
            <td className={`${td} ${col(r.vs_spy)}`}>{pt(r.vs_spy)}</td>{!first && <td className={`${td} ${col(r.ex ?? null)}`}>{pt(r.ex ?? null)}</td>}<td className={`${td} ${col(r.early)}`}>{pt(r.early)}</td><td className={`${td} ${col(r.late)}`}>{pt(r.late)}</td>{!first && <td className={td}>{r.need?.toFixed(1) ?? '—'}</td>}<td className={td}>{r.t?.toFixed(1) ?? '—'}</td>{!first && <td className={td}><Badge tone={VERDICT[r.grade][1]}>{VERDICT[r.grade][0].replace(' in this version', '')}</Badge></td>}</tr>))}</tbody>
      </table>
      <p className="mt-3 text-xs text-gray-500">Worst month: the lowest average result of all trades opened in one month. For shorts, points against the S&amp;P compare with shorting the S&amp;P. The certainty (t) counts every month equally, so it can differ from the averages per trade.</p>
    </Card>
  )
}

function Regime({ d }: { d: SystemResponse }) {
  const b = d.rulebook, fits = b.strategies.filter((s) => d.regime.tags.includes(s.when) && !['missing', 'rejected', 'suspended', 'hypothesis'].includes(s.status))
  const col = { good: 'text-emerald-700', bad: 'text-red-700', plain: 'text-gray-900' }
  return (
    <div className="space-y-5">
      <Card className="p-5"><h2 className="text-base font-semibold text-gray-900">The market on 12 measures</h2>
        <p className="mb-2 mt-1 text-sm text-gray-600">Green helps buyers, red hurts them. This describes today. In our tests since 1994 no single market reading told the next month's direction, but stress readings did go with larger swings.</p>
        <table className="w-full text-sm"><tbody>{d.regime.dimensions.map((x) => <tr key={x.name} className="border-t border-gray-100 align-top"><td className="py-2 pr-3 text-gray-600">{x.name}</td><td className={`whitespace-nowrap py-2 pr-3 font-semibold ${col[x.tone]}`}>{x.state}</td><td className="tnum py-2 text-gray-700">{x.reading}</td></tr>)}</tbody></table></Card>
      <Card className="p-5"><h2 className="text-base font-semibold text-gray-900">What fits this market</h2>
        <p className="mb-2 mt-1 text-sm text-gray-600">Today counts as: {d.regime.tags.filter((t) => t !== 'any').map((t) => b.when[t].toLowerCase()).join(', ') || 'no clear type'}. These are the strategies suited to it that have been tested and not rejected. Most are inconclusive. The match follows the notes, not a test.</p>
        <div className="divide-y divide-gray-100 text-sm">{fits.map((s) => <Strategy key={s.n} s={s} b={b} />)}</div></Card>
    </div>
  )
}

const TABS = ['Leads today', 'Market state', 'Waves', 'What is trending', 'Traders and strategies', 'Every strategy', 'Baseline tests', 'Signals'] as const
export default function System() {
  const { data: d, loading, error } = useAsync(() => api.system(), [])
  const [tab, setTab] = useState<(typeof TABS)[number]>('Leads today')
  const m = d?.available ? d.market : null
  return (
    <div>
      <PageHeader title="Trading system" subtitle={d?.available ? `On the close of ${day(d.as_of)}` : 'Trends, strategies and leads with every check shown'} />
      {loading && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}
      {m && <Card className="mb-5 p-5 text-sm text-gray-700"><p><b className="font-semibold text-gray-900">Market.</b> The S&amp;P 500 is <span className={`tnum font-medium ${tone(m.vs_200d)}`}>{Math.abs(m.vs_200d * 100).toFixed(1)}% {m.up ? 'above' : 'below'}</span> its 200-day average, and {Math.round(m.above * 100)}% of the {m.stocks.toLocaleString()} stocks followed are above theirs.</p>
        <p className="tnum mt-1">Strong trends: {WINS.map((w) => `${w} ${m.counts[w].up} up, ${m.counts[w].down} down`).join('; ')}.</p></Card>}
      {d && <div role="tablist" className="mb-5 flex flex-wrap gap-2">{TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={`rounded-lg px-3 py-1.5 text-sm font-medium ${tab === t ? 'bg-indigo-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-100'}`}>{t}</button>)}</div>}
      {d && !d.available && (tab === 'Leads today' || tab === 'Market state' || tab === 'What is trending') && <Empty message="Built after the next evening run." />}
      {d?.available && tab === 'Leads today' && <Leads d={d} />}
      {d?.available && tab === 'Market state' && <Regime d={d} />}
      {tab === 'Waves' && <Waves />}
      {d && tab === 'Every strategy' && <Strategies b={d.rulebook} />}
      {d && tab === 'Baseline tests' && <div className="space-y-5"><Traded b={d.rulebook} /><Coverage b={d.rulebook} /><details><summary className="cursor-pointer text-sm font-medium text-indigo-700">Earlier versions of these tests, replaced and kept for the record</summary><div className="mt-3"><Results b={d.rulebook} /></div></details></div>}
      {d?.available && tab === 'What is trending' && <Trending d={d} />}
      {d && tab === 'Signals' && <Signals b={d.rulebook} />}
      {d && tab === 'Traders and strategies' && <Traders b={d.rulebook} tags={d.available ? d.regime.tags : []} />}
    </div>
  )
}
