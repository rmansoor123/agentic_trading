import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type BigMovesResponse, type WaveRow, type JournalResponse, type JournalRow, type JournalRule, type StockDay, type What } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, pct, signedPct, mktcap } from '../lib/format'
import { Badge, Button, Card, Empty, ErrorBanner, PageHeader, Spinner } from '../components/ui'

type Side = 'buy' | 'short'
const day = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
const full = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
const tone = (n: number | null | undefined) => (n == null || Math.abs(n) < 0.0005 ? 'text-gray-600' : n > 0 ? 'text-emerald-700' : 'text-red-700')
const sp = (n: number | null | undefined, dp = 1) => (n == null ? '—' : signedPct(n, dp))
const pts = (n: number | null | undefined) => (n == null ? '—' : `${n >= 0 ? '+' : ''}${(n * 100).toFixed(1)}`)
const many = (n: number, one: string, more = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : more}`
const th = 'px-2 pb-2 text-right font-medium', td = 'tnum whitespace-nowrap px-2 py-1.5 text-right'

const LEVEL = new Set(['atr', 'vol_21', 'm_vol', 'base_60', 'cost', 'si'])                     // sizes, not changes: no plus sign
function show(v: number | null | undefined, f: string, k = '') {
  if (v == null) return '—'
  if (f === 'pct') return LEVEL.has(k) ? pct(v, k === 'cost' ? 2 : 1) : signedPct(v)
  if (f === 'pts') return `${pts(v)} points`
  if (f === 'share') return pct(v, 0)
  if (f === 'times') return `${v.toFixed(v < 1 ? 2 : 1)} times`
  if (f === 'usd') return v > 1e5 ? mktcap(v) : usd(v, 2)
  return Number.isInteger(v) ? v.toLocaleString() : v.toFixed(1)
}

function Known({ known, what }: { known: Record<string, number | null>; what: What }) {
  const groups = [...new Set(Object.values(what).map((w) => w[0]))].map((g) => [g, Object.keys(what).filter((k) => what[k][0] === g && k in known)] as const).filter(([, k]) => k.length)
  return (
    <div className="grid gap-x-8 gap-y-4 md:grid-cols-2 xl:grid-cols-3">
      {groups.map(([g, ks]) => <div key={g}><h4 className="text-xs font-semibold text-gray-500">{g}</h4>
        <dl className="text-sm">{ks.map((k) => <div key={k} className="flex justify-between gap-3 border-t border-gray-100 py-1"><dt className="text-gray-600">{what[k][1]}</dt><dd className="tnum shrink-0 text-gray-900">{show(known[k], what[k][2], k)}</dd></div>)}</dl></div>)}
    </div>
  )
}

const Limits = ({ x }: { x: string[] }) => <ul className="mt-2 list-disc space-y-0.5 rounded-md bg-amber-50 py-2 pl-7 pr-3 text-sm text-amber-900">{x.map((l) => <li key={l}>{l}</li>)}</ul>

function Rule({ r, d }: { r: JournalRule; d: JournalResponse }) {
  const mine = d.rows.filter((x) => x.kind === 'candidate' && x.as_of === d.as_of && x.n === r.n && x.side === r.side), o = d.odds[`${r.n} ${r.side}`], buy = r.side === 'buy'
  return (
    <Card className="p-5 text-sm text-gray-700">
      <div className="flex flex-wrap items-center gap-2"><h3 className="text-base font-semibold text-gray-900">{r.name}</h3><Badge tone={buy ? 'green' : 'red'}>{buy ? 'Buy' : 'Short'}</Badge><Badge tone={r.grade === 'promising' ? 'indigo' : 'gray'}>{r.grade === 'promising' ? 'Promising, not proven' : 'Inconclusive'}</Badge></div>
      <p className="mt-1">{r.rule}</p>
      <p className="mt-2"><b className="font-medium text-gray-900">Evidence.</b> {r.evidence}{o && <> Within 21 sessions of its past signals the price {buy ? 'rose' : 'fell'} 10% in {pct(o.for, 0)} of cases and {buy ? 'fell' : 'rose'} 10% in {pct(o.against, 0)}. For all stocks it is {pct(buy ? d.odds.all.up : d.odds.all.down, 0)} and {pct(buy ? d.odds.all.down : d.odds.all.up, 0)}.</>}</p>
      <Limits x={r.limits} />
      {mine.length > 0
        ? <div className="mt-3"><h4 className="font-medium text-gray-900">New tonight{r.named > r.written ? `, the ${r.written} most traded of ${r.named}` : ''}</h4>{mine.map((x) => <Lead key={x.ticker} rows={[x]} d={d} rule />)}</div>
        : <p className="mt-3 text-gray-600">No new signal tonight.</p>}
      {r.running.length > 0 && <div className="mt-3"><h4 className="font-medium text-gray-900">Signalled earlier, still inside the holding time{r.running_all > r.running.length ? ` (${r.running.length} of ${r.running_all})` : ''}</h4>
        <ul className="mt-1 divide-y divide-gray-100">{r.running.map((x) => <li key={x.t} className="flex flex-wrap items-baseline justify-between gap-x-3 py-1"><span><Link to={`/research?ticker=${x.t}`} className="font-medium text-gray-900 hover:text-indigo-700">{x.t}</Link> <span className="text-gray-600">{x.name}</span></span>
          <span className="tnum text-gray-600">since {day(x.entry)}: <span className={tone(x.so_far)}>{sp(x.so_far)}</span>{x.out && `, ends ${day(x.out)}`}</span></li>)}</ul></div>}
    </Card>
  )
}

/** One stock and side; the same stock on several lists is one lead with several sources. */
function Lead({ rows, d, rule = false }: { rows: JournalRow[]; d: JournalResponse; rule?: boolean }) {
  const [open, setOpen] = useState(false), x = rows[0], limits = [...new Set(rows.flatMap((r) => r.limits))], own = rule ? limits.filter((l) => !d.rules.some((r) => r.limits.includes(l))) : limits
  return (
    <div className="border-t border-gray-100 py-3 text-sm first:border-t-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <div><Link to={`/research?ticker=${x.ticker}`} className="font-semibold text-gray-900 hover:text-indigo-700">{x.ticker}</Link> <span className="text-gray-600">{x.name}</span></div>
        <div className="tnum text-gray-600">{x.close != null && <>closed at {usd(x.close, 2)}</>}{x.dollars ? `, ${mktcap(x.dollars)} a day` : ''}</div>
      </div>
      {rows.map((r) => <p key={r.source} className="mt-1 text-gray-700">{!rule && <><b className="font-medium text-gray-900">{r.source}.</b> {r.evidence} </>}<span className="tnum">Hold {r.hold} sessions{r.exit_date ? `, to ${day(r.exit_date)}` : ''}{r.stop != null ? `, stop ${pct(Math.abs(r.stop))} away` : ''}{r.target != null ? `, target ${pct(Math.abs(r.target))} away` : ''}.</span></p>)}
      {own.length > 0 && <Limits x={own} />}
      {Object.keys(x.known).length > 0 && <button onClick={() => setOpen(!open)} aria-expanded={open} className="mt-2 text-sm font-medium text-indigo-700 hover:text-indigo-900">{open ? 'Hide' : 'Show'} what was known that evening</button>}
      {open && !rule && x.known_at !== 'that evening' && <p className="mt-2 text-sm text-gray-600">{x.known_at ? 'Worked out later, from data cut off that evening.' : 'Filled in later from the history database.'}</p>}
      {open && <div className="mt-3"><Known known={x.known} what={d.labels} /></div>}
    </div>
  )
}

function Tonight({ d }: { d: JournalResponse }) {
  const [all, setAll] = useState(false), FIRST = 6
  const rows = d.rows.filter((r) => r.as_of === d.as_of && r.kind === 'list')
  const by = (side: Side) => [...new Set(rows.filter((r) => r.side === side).map((r) => r.ticker))].map((t) => rows.filter((r) => r.side === side && r.ticker === t)).sort((a, b) => b.length - a.length || (b[0].dollars ?? 0) - (a[0].dollars ?? 0))
  const order = (a: JournalRule, b: JournalRule) => +(b.grade === 'promising') - +(a.grade === 'promising') || b.written - a.written || b.running.length - a.running.length
  return (
    <div className="space-y-6">
      <Card className="p-5 text-sm text-gray-700"><p><b className="font-semibold text-gray-900">None of these is a proven winner.</b> They are the best-supported ideas we have for {day(d.trade_date)}, each with what its test showed and what speaks against it. A tested strategy that lost money after costs, or fell behind the average stock, makes no candidate.</p></Card>
      <section><h2 className="mb-3 text-lg font-semibold text-gray-900">From the daily lists</h2>
        <div className="grid items-start gap-5 lg:grid-cols-2">{(['buy', 'short'] as const).map((s) => <Card key={s} className="p-5"><h3 className="mb-1 text-base font-semibold text-gray-900">{s === 'buy' ? 'Buys' : 'Shorts'} <span className="tnum font-normal text-gray-500">{by(s).length}</span></h3>
          {by(s).length ? <>{by(s).slice(0, all ? 99 : FIRST).map((g) => <Lead key={g[0].ticker} rows={g} d={d} />)}{by(s).length > FIRST && <Button variant="secondary" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${by(s).length}`}</Button>}</> : <p className="text-sm text-gray-600">None tonight.</p>}</Card>)}</div></section>
      <section><h2 className="text-lg font-semibold text-gray-900">From the tested strategies</h2>
        <p className="mb-3 mt-1 text-sm text-gray-600">Most of these signal at month end or after earnings, so many evenings bring nothing new. Joining an earlier signal late is not what was tested.</p>
        <div className="grid items-start gap-5 lg:grid-cols-2">{(['buy', 'short'] as const).map((s) => <div key={s} className="space-y-5">{d.rules.filter((r) => r.side === s).sort(order).map((r) => <Rule key={r.n} r={r} d={d} />)}</div>)}</div></section>
    </div>
  )
}

/** Everybody the lists looked at, not only those they took. */
function PassedOver({ d }: { d: JournalResponse }) {
  const [open, setOpen] = useState(false), q = d.quality ?? [], p = d.passed_over ?? [], taken = q.reduce((a, x) => a + x.taken.named, 0), left = q.reduce((a, x) => a + x.left.named, 0)
  if (!q.length) return null
  const cell = (x: { named: number; over: number; ex: number | null }) => <><td className={td}>{x.named}</td><td className={td}>{x.over}</td><td className={`${td} ${tone(x.ex)}`}>{pts(x.ex)}</td></>
  return (
    <Card className="overflow-x-auto p-5 text-sm text-gray-700">
      <h2 className="text-base font-semibold text-gray-900">Taken against passed over</h2>
      <p className="mt-1">Since {day(d.quality_since ?? d.as_of)} every stock a list or strategy looked at is written down, with the reason when it was not taken: {taken.toLocaleString()} taken, {left.toLocaleString()} passed over. Both are followed for the same time, before costs and stops, against the average stock.</p>
      <table className="mt-3 w-full min-w-[760px]"><thead><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">Source</th><th className={th}>Taken</th><th className={th}>Over</th><th className={th}>Points</th><th className={th}>Passed over</th><th className={th}>Over</th><th className={th}>Points</th></tr></thead>
        <tbody>{q.map((x) => <tr key={x.source + x.side} className="border-t border-gray-100"><td className="py-1.5 pr-2 text-gray-900">{x.source} <Badge tone={x.side === 'buy' ? 'green' : 'red'}>{x.side === 'buy' ? 'Buy' : 'Short'}</Badge></td>{cell(x.taken)}{cell(x.left)}</tr>)}</tbody></table>
      {p.length > 0 && <Button variant="secondary" onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Show'} the {p.length.toLocaleString()} passed over tonight</Button>}
      {open && <div className="mt-3 max-h-96 overflow-y-auto"><table className="w-full"><tbody>{p.map((x) => <tr key={x.source + x.side + x.ticker} className="border-t border-gray-100"><td className="py-1.5 pr-3"><Link to={`/research?ticker=${x.ticker}`} className="font-medium text-gray-900 hover:text-indigo-700">{x.ticker}</Link></td><td className="py-1.5 pr-3">{x.source}, {x.side}</td><td className="py-1.5">{x.why}</td></tr>)}</tbody></table></div>}
    </Card>
  )
}

const STATUS = { waiting: 'Waiting for the open', open: 'Open', closed: 'Closed', no_fill: 'Not filled' }
function Record({ d }: { d: JournalResponse }) {
  const [side, setSide] = useState<'all' | Side>('all'), [source, setSource] = useState('all'), [n, setN] = useState(60), [open, setOpen] = useState<string | null>(null)
  const rows = d.rows.filter((r) => (side === 'all' || r.side === side) && (source === 'all' || r.source === source)), closed = d.summary.reduce((a, s) => a + s.closed, 0)
  return (
    <div className="space-y-5">
      <Card className="overflow-x-auto p-5">
        <h2 className="text-base font-semibold text-gray-900">How each source is doing</h2>
        <p className="mt-1 text-sm text-gray-700">Every lead is written down the evening before it can trade and is never changed or removed. {closed === 0 ? 'None has closed yet.' : closed < 30 ? `Only ${many(closed, 'lead has', 'leads have')} closed so far, too few to say anything.` : 'A source needs 30 closed leads before its average means much.'}</p>
        <table className="mt-3 w-full min-w-[640px] text-sm"><thead><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">Source</th>{['Waiting', 'Open', 'Closed', 'Gained', 'After costs', 'Against S&P', 'Worst'].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
          <tbody>{d.summary.map((s) => <tr key={s.source + s.side} className="border-t border-gray-100"><td className="py-1.5 pr-2 text-gray-900">{s.source} <Badge tone={s.side === 'buy' ? 'green' : 'red'}>{s.side === 'buy' ? 'Buy' : 'Short'}</Badge></td>
            <td className={td}>{s.waiting}</td><td className={td}>{s.open}</td><td className={td}>{s.closed}</td><td className={td}>{s.win == null ? '—' : pct(s.win, 0)}</td><td className={`${td} ${tone(s.net)}`}>{sp(s.net)}</td><td className={`${td} ${tone(s.vs_spy)}`}>{pts(s.vs_spy)}</td><td className={`${td} ${tone(s.worst)}`}>{sp(s.worst)}</td></tr>)}</tbody></table>
      </Card>
      <PassedOver d={d} />
      <Card className="overflow-x-auto p-5">
        <div className="mb-3 flex flex-wrap items-center gap-2 text-sm"><h2 className="mr-2 text-base font-semibold text-gray-900">Every lead</h2>
          {(['all', 'buy', 'short'] as const).map((s) => <button key={s} onClick={() => setSide(s)} aria-pressed={side === s} className={`rounded-md px-3 py-1 font-medium ${side === s ? 'bg-indigo-50 text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{s === 'all' ? 'Both sides' : s === 'buy' ? 'Buys' : 'Shorts'}</button>)}
          <select aria-label="Source" value={source} onChange={(e) => setSource(e.target.value)} className="rounded-md border border-gray-300 bg-white px-2 py-1 text-gray-700"><option value="all">All sources</option>{[...new Set(d.summary.map((s) => s.source))].map((s) => <option key={s}>{s}</option>)}</select></div>
        <table className="w-full min-w-[820px] text-sm"><thead><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">Evening of</th><th className="pb-2 text-left font-medium">Stock</th><th className="pb-2 text-left font-medium">Source</th><th className="pb-2 text-left font-medium">Status</th><th className={th}>Sessions</th><th className={th}>Before costs</th><th className={th}>After costs</th><th className={th}>Against S&amp;P</th></tr></thead>
          <tbody>{rows.slice(0, n).map((r) => { const k = `${r.as_of}${r.side}${r.ticker}${r.source}`
            return [<tr key={k} className="border-t border-gray-100"><td className="tnum whitespace-nowrap py-1.5 pr-3 text-gray-600">{day(r.as_of)}</td><td className="py-1.5 pr-3"><button aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)} className="font-medium text-gray-900 hover:text-indigo-700">{r.ticker}</button> <Badge tone={r.side === 'buy' ? 'green' : 'red'}>{r.side === 'buy' ? 'Buy' : 'Short'}</Badge></td>
              <td className="py-1.5 pr-3 text-gray-700">{r.source}</td><td className="whitespace-nowrap py-1.5 text-gray-700">{STATUS[r.status]}</td><td className={td}>{r.days || '—'}</td><td className={`${td} ${tone(r.ret)}`}>{sp(r.ret)}</td><td className={`${td} ${tone(r.net)}`}>{sp(r.net)}</td><td className={`${td} ${tone(r.vs_spy)}`}>{pts(r.vs_spy)}</td></tr>,
            open === k && <tr key={`${k}o`}><td colSpan={8} className="bg-gray-50 px-4"><Lead rows={[r]} d={d} /></td></tr>] })}</tbody></table>
        {rows.length === 0 && <Empty message="No lead fits this choice." />}
        {rows.length > n && <div className="mt-4 text-center"><Button variant="secondary" onClick={() => setN(n + 100)}>Show more ({(rows.length - n).toLocaleString()} left)</Button></div>}
      </Card>
    </div>
  )
}

/** Two questions apart: will it move, and which way. */
function Waves({ rows, name }: { rows: WaveRow[]; name: (k: string) => string }) {
  const [own, setOwn] = useState(false), r = rows.filter((x) => (x.size === 'own') === own), shown = rows.filter((x) => x.shown.length)
  const range = (x: { low: number; high: number } | null, f: (n: number) => string) => (x ? `${f(x.low)} to ${f(x.high)}` : '')
  const words = (w: { feature: string; weight: number }[]) => w.slice(0, 4).map((x) => `${name(x.feature).toLowerCase()} (${x.weight > 0 ? 'high' : 'low'})`).join(', ')
  const list = (x: WaveRow, s: Side) => { const l = x.check.lists[s]; return <td className={`${td} ${x.shown.includes(s) ? tone(l?.ex) : 'text-gray-600'}`}>{l ? pts(l.ex) : '—'}<div className="text-xs text-gray-500">{l && range(l, pts)}</div></td> }
  return (
    <Card className="overflow-x-auto p-5 text-sm text-gray-700">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-base font-semibold text-gray-900">Will it move, and which way?</h2>
        <div className="flex gap-1">{([['Fixed size', false], ['Against its own swings', true]] as const).map(([t, v]) => <button key={t} aria-pressed={own === v} onClick={() => setOwn(v)} className={`rounded-md px-3 py-1 font-medium ${own === v ? 'bg-indigo-50 text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{t}</button>)}</div></div>
      <p className="mt-1">Learned on 2014 to 2020, checked on 2021 to 2026. A score puts two stocks of the same evening in order: 50% is a coin. {own ? 'Here a move is big when it is twice what the stock usually does in that time. Calm stocks do that more often than jumpy ones, so usual swings alone score below 50%; read the other way round they would be right about 62% of the time.' : 'Here a move is big when it reaches the size shown, up or down.'}</p>
      <table className="mt-3 w-full min-w-[820px]"><thead><tr className="align-bottom text-xs text-gray-500"><th className="pb-2 text-left font-medium">Within</th><th className={th}>Moved</th><th className={th}>Of the likeliest tenth</th><th className={th}>Will it move: right</th><th className={th}>By usual swings alone</th><th className={th}>Which way: right</th><th className={th}>Buy list, points</th><th className={th}>Short list, points</th></tr></thead>
        <tbody>{r.map((x) => <tr key={x.h} className="border-t border-gray-100 align-top"><td className="py-1.5 text-gray-900">{x.h} sessions{x.size !== 'own' && `, ${pct(x.size, 0)}`}</td><td className={td}>{pct(x.check.moved, 0)}</td><td className={td}>{pct(x.check.top, 0)}</td><td className={td}>{x.check.potential ? pct(x.check.potential.mean, 1) : '—'}</td><td className={td}>{x.check.plain ? pct(x.check.plain.mean, 1) : '—'}</td>
          <td className={td}>{x.check.direction ? pct(x.check.direction.mean, 1) : '—'}<div className="text-xs text-gray-500">{range(x.check.direction, (n) => pct(n, 1))}</div></td>{list(x, 'buy')}{list(x, 'short')}</tr>)}</tbody></table>
      <p className="mt-3">The lists take, from the fifth most likely to move, the tenth leaning most up or down: points ahead of the average stock after costs, with the likely range. {shown.length ? `Direction held up in ${shown.length} of ${rows.length} cases, by our rule.` : <b className="font-medium text-gray-900">In none of the {rows.length} cases did the direction hold up, so this makes no leads.</b>}</p>
      {r.length > 0 && <p className="mt-2">What weighs most at 21 sessions. Moving: {words((r.find((x) => x.h === 21) ?? r[0]).why_potential)}. Up rather than down: {words((r.find((x) => x.h === 21) ?? r[0]).why_direction)}.</p>}
    </Card>
  )
}

function Moves({ b, setYear }: { b: BigMovesResponse; setYear: (y: number) => void }) {
  const s = b.study, c = s.sides.buy.check, l = s.sides.buy.learn, [all, setAll] = useState(false), name = (k: string) => b.what[k]?.[1] ?? k
  const rows = useMemo(() => s.conditions.filter((x) => all || x.held).sort((x, y) => Math.abs(y.lean_later) - Math.abs(x.lean_later)), [s, all])
  const cols = ['r_126', 'rs_252', 'hi_252', 'atr', 'sales_g', 'profit_y', 'e_beat', 'si'].filter((k) => k in b.what)
  return (
    <div className="space-y-5">
      {b.waves?.rows && <Waves rows={b.waves.rows} name={name} />}
      <Card className="p-5 text-sm text-gray-700">
        <h2 className="text-base font-semibold text-gray-900">The first study: 30% within 63 sessions, up against down</h2>
        <p className="mt-1">A big move is 30% within 63 sessions, counted from the next open. From 2021 on, {pct(s.base.check.rise, 0)} of stock-days came before a big rise and {pct(s.base.check.fall, 0)} before a big fall. Losers and companies that no longer trade are counted.</p>
        <p className="mt-2">Using 2014 to 2020 only, a fixed rule picked the best mix of conditions for buys: {s.sides.buy.profile.map((p) => `${name(p.feature).toLowerCase()} (${p.end})`).join(', ')}. In those years it was {pts(l.ex_63)} points ahead of the average stock after 63 sessions. <b className="font-medium text-gray-900">On the years it had not seen it failed: {pts(c.ex_63).replace('-', '−')} points</b> (likely between {pts(c.low_63).replace('-', '−')} and {pts(c.high_63)}), with {pct(c.hit, 0)} big rises against {pct(c.wrong, 0)} big falls. For shorts, no condition was good enough to start with. So this study makes no leads.</p>
      </Card>
      <div className="grid items-start gap-5 lg:grid-cols-3">
        <Card className="p-5"><h2 className="text-base font-semibold text-gray-900">By market</h2><table className="mt-2 w-full text-sm"><thead><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">2014 to 2026</th><th className={th}>Rose 30%</th><th className={th}>Fell 30%</th></tr></thead>
          <tbody>{s.market.map((m) => <tr key={m.state} className="border-t border-gray-100"><td className="py-1.5 text-gray-900">{m.state}</td><td className={td}>{pct(m.rise, 0)}</td><td className={td}>{pct(m.fall, 0)}</td></tr>)}</tbody></table></Card>
        <Card className="overflow-x-auto p-5 lg:col-span-2"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-base font-semibold text-gray-900">Condition by condition</h2><button aria-pressed={all} onClick={() => setAll(!all)} className="text-sm font-medium text-indigo-700">{all ? 'Only those with the same direction in both periods' : `Show all ${s.conditions.length}`}</button></div>
          <p className="mt-1 text-sm text-gray-600">Lean: how much more often such stocks rose 30% than fell 30%, in points, against all stocks. {s.conditions.filter((x) => x.held).length} of {s.conditions.length} pointed the same way in both periods. Those that did so clearly both times: {s.conditions.filter((x) => x.held && x.lean_p < 0.05 && x.lean_p_later < 0.05).map((x) => `${name(x.feature).toLowerCase()} (${x.end === 'high' ? 'highest' : 'lowest'})`).join(', ') || 'none'}.</p>
          <div className="mt-2 max-h-96 overflow-y-auto"><table className="w-full min-w-[460px] text-sm"><thead className="sticky top-0 bg-white"><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">Highest or lowest fifth</th><th className={th}>Lean 2014 to 2020</th><th className={th}>Lean 2021 to 2026</th><th className={th}>Rose / fell, later</th></tr></thead>
            <tbody>{rows.map((x) => <tr key={x.feature + x.end} className="border-t border-gray-100"><td className="py-1.5 pr-2 text-gray-900">{name(x.feature)}, {x.end === 'high' ? 'highest' : 'lowest'}</td><td className={`${td} ${tone(x.lean)}`}>{pts(x.lean)}</td><td className={`${td} ${tone(x.lean_later)}`}>{pts(x.lean_later)}</td><td className={td}>{pct(x.rise_later, 0)} / {pct(x.fall_later, 0)}</td></tr>)}</tbody></table></div></Card>
      </div>
      <Card className="overflow-x-auto p-5"><div className="flex flex-wrap items-center gap-3"><h2 className="text-base font-semibold text-gray-900">The biggest moves of</h2><select aria-label="Year" value={b.year} onChange={(e) => setYear(+e.target.value)} className="rounded-md border border-gray-300 bg-white px-2 py-1 text-sm">{b.years.map((y) => <option key={y}>{y}</option>)}</select></div>
        <p className="mt-1 text-sm text-gray-600">The 25 largest rises, then the 25 largest falls, and how each looked on the evening before. These were picked after the fact, so what they share is not a signal.</p>
        <table className="mt-3 w-full min-w-[900px] text-sm"><thead><tr className="align-bottom text-xs text-gray-500"><th className="pb-2 text-left font-medium">Stock</th><th className="pb-2 text-left font-medium">Evening of</th><th className={th}>Furthest</th><th className={th}>After 63 sessions</th>{cols.map((k) => <th key={k} className={th}>{name(k)}</th>)}</tr></thead>
          <tbody>{b.rows.map((r) => <tr key={r.ticker + r.date} className="border-t border-gray-100"><td className="py-1.5 pr-2 font-medium text-gray-900">{r.ticker.replace(/(_old\d*)?~$/, '')}{r.ticker.endsWith('~') && <span className="ml-1 text-xs font-normal text-gray-500">gone</span>}</td><td className="tnum whitespace-nowrap py-1.5 text-gray-600">{full(r.date)}</td><td className={`${td} font-medium ${tone(r.move as number | null)}`}>{sp(r.move as number | null, 0)}</td><td className={`${td} ${tone(r.ret_63 as number | null)}`}>{sp(r.ret_63 as number | null, 0)}</td>{cols.map((k) => <td key={k} className={td}>{show(r[k] as number | null, b.what[k][2], k)}</td>)}</tr>)}</tbody></table></Card>
    </div>
  )
}

function Lookup({ last }: { last?: string }) {
  const [t, setT] = useState(''), [on, setOn] = useState(''), [r, setR] = useState<StockDay | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null)
  const go = () => { setBusy(true); setError(null); api.stockDay(t.trim(), on).then(setR).catch((e: Error) => { setR(null); setError(e.message) }).finally(() => setBusy(false)) }
  const box = 'rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900'
  return (
    <div className="space-y-5">
      <Card className="p-5"><h2 className="text-base font-semibold text-gray-900">What was known, and what happened next</h2>
        <p className="mt-1 text-sm text-gray-700">Any stock above $5 with $20M traded a day, on any evening since 2014. Add ~ for a company that no longer trades, such as TWTR~.</p>
        <form className="mt-3 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); if (t.trim() && on) go() }}>
          <label className="text-sm text-gray-600">Stock<input value={t} onChange={(e) => setT(e.target.value)} placeholder="NVDA" className={`${box} ml-2 w-28 uppercase`} /></label><label className="text-sm text-gray-600">Evening of<input type="date" min="2014-01-02" max={last} value={on} onChange={(e) => setOn(e.target.value)} className={`${box} ml-2`} /></label>
          <Button type="submit" disabled={busy || !t.trim() || !on}>{busy ? 'Looking…' : 'Look up'}</Button></form></Card>
      {error && <ErrorBanner message={error} />}
      {r && !r.available && <Empty message="Not in the database: it did not trade enough that day, or has another symbol." />}
      {r?.available && <>
        <Card className="overflow-x-auto p-5"><h2 className="text-base font-semibold text-gray-900">{r.ticker}, bought at the open after {full(r.date)}</h2><p className="text-sm text-gray-600">{[r.industry, r.sector].filter(Boolean).join(', ') || 'Industry unknown'}</p>
          <table className="mt-3 w-full min-w-[720px] text-sm"><thead><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">After</th>{['Return', 'Against S&P', 'Against sector', 'Against industry', 'Best on the way', 'Worst on the way', 'Daily swing'].map((h) => <th key={h} className={th}>{h}</th>)}<th className="pb-2 pl-3 text-left font-medium">Record</th></tr></thead>
            <tbody>{r.horizons.map((h) => (
              <tr key={h.h} className="border-t border-gray-100"><td className="tnum py-1.5 text-gray-900">{many(h.h, 'session')}</td><td className={`${td} font-medium ${tone(h.ret)}`}>{sp(h.ret)}</td><td className={`${td} ${tone(h.mkt)}`}>{pts(h.mkt)}</td><td className={`${td} ${tone(h.sec)}`}>{pts(h.sec)}</td><td className={`${td} ${tone(h.ind)}`}>{pts(h.ind)}</td><td className={td}>{sp(h.mfe)}</td><td className={td}>{sp(h.mae)}</td><td className={td}>{h.vol == null ? '—' : pct(h.vol)}</td><td className={`py-1.5 pl-3 ${h.ok ? 'text-gray-600' : 'text-amber-800'}`}>{h.state}</td></tr>))}</tbody></table>
          <p className="mt-3 text-sm text-gray-700">{(['up', 'down'] as const).map((k) => <span key={k} className="tnum mr-6 block sm:inline">{k === 'up' ? 'Rose' : 'Fell'} {Object.entries(r.reached[k]).filter(([, n]) => n).map(([p, n]) => `${p}% on session ${n}`).join(', ') || `less than ${Object.keys(r.reached[k])[0]}%`}.</span>)}</p></Card>
        <Card className="p-5"><h2 className="mb-3 text-base font-semibold text-gray-900">Known at the close of {full(r.date)}</h2><Known known={r.known} what={r.what} /></Card></>}
    </div>
  )
}

function Gaps({ b }: { b: BigMovesResponse }) {
  const y = b.database.years, sum = (i: number) => y.reduce((a, x) => a + (x.states['63']?.[i] ?? 0), 0), total = y.reduce((a, x) => a + x.rows, 0), e = b.database.endings, held = b.database.known_by_year
  const kinds = held ? [...new Set(held.map((x) => x.what))] : [], share = (k: string, y: string, gone: boolean) => { const v = held?.find((x) => x.what === k && x.year === y && x.gone === gone)?.share; return v == null ? '—' : pct(v, 0) }
  const S: [string, number, string][] = [['Clean', 0, 'used'], ['The company left the exchange', 5, 'used, at the last price: bought, merged or failed'], ['Our prices stop, and nothing proves the company left', 7, 'left out'], ['Halted on the last day', 4, 'used, sold at the next open'], ['Not over yet', 1, 'left out until it is'], ['Crosses a doubtful price record', 2, 'left out'], ['No price on the last day, no proof of a halt', 3, 'left out'], ['No opening price to buy at', 6, 'left out']]
  return (
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <Card className="p-5 text-sm text-gray-700"><h2 className="text-base font-semibold text-gray-900">What the database holds</h2>
        <p className="mt-1">{b.database.rows.toLocaleString()} stock-days, {full(b.database.first)} to {full(b.database.last)}. State of the 63-session result:</p>
        <table className="mt-3 w-full"><tbody>{S.map(([n, i, u]) => <tr key={n} className="border-t border-gray-100 align-top"><td className="py-1.5 pr-2 text-gray-900">{n}<div className="text-xs text-gray-500">{u}</div></td><td className={td}>{sum(i).toLocaleString()}</td><td className={td}>{(sum(i) / total * 100).toFixed(2)}%</td></tr>)}</tbody></table></Card>
      <Card className="p-5 text-sm text-gray-700"><h2 className="text-base font-semibold text-gray-900">What it cannot tell</h2>
        <ul className="mt-2 list-disc space-y-2 pl-5">
          <li>For companies that no longer trade much is missing: see the table below. Insider buying and news are missing for all of them, so {b.living_only.map((k) => (b.what[k]?.[1] ?? k).toLowerCase()).join(', ')} are shown but never tested.</li>
          <li>Short interest starts in 2018, and whether a stock could be borrowed on a past day is not known.</li>
          <li>Statements count from the session after filing. For older filings the exact date is sometimes estimated.</li>
          <li>Industries are today's, so a company that changed its business is filed under the new one.</li>
          <li>A gap in trading counts as a halt only when the regulator's daily files show the stock was known but did not trade. Those files start in August 2018; older gaps without proof are left out.</li>
          {e && <li>{many(Object.values(e).reduce((a, v) => a + v, 0), 'price record stops', 'price records stop')} before the last session. {((e['delisted'] ?? 0)).toLocaleString()} are confirmed: the company was removed from the exchange and the regulator's files show no trade afterwards. {(e['listed gone'] ?? 0).toLocaleString()} are listed as gone by our data vendor only, most from before those files begin. {((e['silent'] ?? 0) + (e['feed lost'] ?? 0)).toLocaleString()} are unresolved: the stock went on trading elsewhere, or nobody says why it stopped. Their results are left out.</li>}
        </ul></Card>
      {held && <Card className="overflow-x-auto p-5 text-sm text-gray-700 lg:col-span-2"><h2 className="text-base font-semibold text-gray-900">How much is known, year by year</h2>
        <p className="mt-1">Share of stock-days with the fact. The second number is for companies that no longer trade.</p>
        <table className="mt-3 w-full min-w-[640px]"><thead><tr className="text-xs text-gray-500"><th className="pb-2 text-left font-medium">Year</th>{kinds.map((k) => <th key={k} className={th}>{k}</th>)}</tr></thead>
          <tbody>{y.map((q) => <tr key={q.year} className="border-t border-gray-100"><td className="py-1.5 text-gray-900">{q.year}</td>{kinds.map((k) => <td key={k} className={td}>{share(k, q.year, false)} <span className="text-gray-500">/ {share(k, q.year, true)}</span></td>)}</tr>)}</tbody></table></Card>}
    </div>
  )
}

const TABS = ['Research candidates', 'Lead journal', 'Before big moves', 'Look up a day', 'Data limits'] as const
export default function Journal() {
  const [tab, setTab] = useState<(typeof TABS)[number]>('Research candidates'), [year, setYear] = useState<number | undefined>()
  const j = useAsync(() => api.journal(), []), b = useAsync(() => api.bigMoves(year), [year]), mine = tab === 'Research candidates' || tab === 'Lead journal', study = tab === 'Before big moves' || tab === 'Data limits'
  const at = mine ? j : study ? b : null
  return (
    <div>
      <PageHeader title="Research and journal" subtitle={j.data?.available ? `For ${full(j.data.trade_date)}, on the close of ${day(j.data.as_of)}` : 'Candidates with their evidence, and what became of every lead'} />
      <div role="tablist" className="mb-5 flex flex-wrap gap-2">{TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={`rounded-lg px-3 py-1.5 text-sm font-medium ${tab === t ? 'bg-indigo-600 text-white' : 'border border-gray-300 bg-white text-gray-700 hover:bg-gray-50'}`}>{t}</button>)}</div>
      {at?.loading && !at.data && <Spinner />}
      {at?.error && <ErrorBanner message={at.error} />}
      {at?.data && !at.data.available && <Empty message={mine ? 'Built after the next evening run.' : 'Built by the weekly run on Sunday.'} />}
      {j.data?.available && tab === 'Research candidates' && <Tonight d={j.data} />}
      {j.data?.available && tab === 'Lead journal' && <Record d={j.data} />}
      {b.data?.available && tab === 'Before big moves' && <Moves b={b.data} setYear={setYear} />}
      {b.data?.available && tab === 'Data limits' && <Gaps b={b.data} />}
      {tab === 'Look up a day' && <Lookup last={j.data?.as_of} />}
    </div>
  )
}
