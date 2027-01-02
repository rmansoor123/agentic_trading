import { useState } from 'react'
import { Link } from 'react-router-dom'
import { pct, signedPct, usd } from '../lib/format'
import { register, useStamps, type Borrow, type Hist, type Slim, type StockRow, type Test } from '../lib/register'
import { useAsync } from '../lib/useAsync'
import { Box, Choose, Head, td, tx } from './Research'
import { Badge, Card, Empty, ErrorBanner, Spinner } from './ui'

const day = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
const TONE: Record<Hist, 'green' | 'red' | 'amber' | 'gray'> = { promising: 'green', inconclusive: 'amber', researched: 'amber', untested: 'gray', descriptive: 'gray', rejected: 'red' }
export const MODULE: Record<string, string> = { plan: 'Morning plan', system: 'Trading system', practice: 'Practice trades', book: 'Portfolio management', morning: 'Morning brief', strategies: 'Baseline rules', intel: 'Ranked setups', board: 'Board', predicted: 'Predicted', ideas: 'Ideas by style' }
const SIDE: Record<string, string> = { buy: 'Buy', short: 'Short', pair: 'Pair' }
const sideBadge = (s: string) => <Badge tone={s === 'buy' ? 'green' : s === 'pair' ? 'gray' : 'red'}>{SIDE[s] ?? s}</Badge>
const price = (v: number | null | undefined) => (v == null ? '—' : usd(v, 2))

/** What our tests say about the exact plan of a strategy, in the same words on every page. */
export function Stamp({ k }: { k: string }) {
  const s = useStamps()[k]
  return s ? <span title={`${s.means}${s.context ? ` Tested was: ${s.context}. It differs in: ${s.differs.join(', ')}.` : ''}`}><Badge tone={TONE[s.history]}>{s.words}</Badge></span> : null
}

export function BorrowNote({ b }: { b: Borrow }) {
  const how = b.status === 'unknown' ? 'Nobody knows yet whether the shares can be borrowed' : b.status === 'hard' ? 'Shares are probably hard to borrow' : b.status === 'confirmed' ? 'A lender confirmed the shares' : 'Shares are probably easy to borrow'
  return (
    <p className="mt-1 text-sm text-gray-600">{how}{b.short_interest != null && `; ${pct(b.short_interest, 0)} of the shares are sold short`}{b.worst_5 != null && `; its fastest rise in five days was ${signedPct(b.worst_5, 0)}`}. {b.squeeze.length > 0 && `Squeeze danger: ${b.squeeze.join(', ')}. `}A stop does not cap the loss.</p>
  )
}

/** One line on top of a page when something on it is not of the session it should be. */
export function SessionNote({ page }: { page: string }) {
  const { data: d } = useAsync(() => register.pageFresh(page), [page])
  if (!d || (!d.warn.length && !d.closed)) return null
  return (
    <div role="status" className={`mb-4 rounded-lg border px-4 py-2 text-sm ${d.warn.length ? 'border-amber-200 bg-amber-50 text-amber-900' : 'border-gray-200 bg-white text-gray-700'}`}>
      {d.closed && d.words}{d.warn.map((w) => <span key={w.name} className="block"><b className="font-semibold">{w.name}:</b> {w.words}</span>)}
    </div>
  )
}

export function FreshTable() {
  const { data: d, error } = useAsync(register.fresh, [])
  if (error) return <ErrorBanner message={error} />
  if (!d) return <Spinner />
  return (
    <Box title="Is every output of the right session?" text={<>{d.words} {d.compatible ? 'The outputs of the evening fit together.' : 'The outputs of the evening are not all of the same session.'} {d.note}</>}>
      <div className="overflow-x-auto"><table className="w-full text-sm"><Head cols={[['Output', true], ['State', true], ['What that means', true]]} /><tbody>{d.sources.map((s) => <tr key={s.key} className="border-t border-gray-100 align-top"><td className={`${tx} font-medium text-gray-900`}>{s.name}</td><td className={tx}><Badge tone={s.state === 'current' ? 'green' : s.usable || s.state === 'market closed' ? 'gray' : 'amber'}>{s.state}</Badge></td><td className={tx}>{s.words}</td></tr>)}</tbody></table></div>
    </Box>
  )
}

function Row({ r }: { r: Slim }) {
  const v = r.value
  return (
    <tr className="border-t border-gray-100 align-top">
      <td className={tx}><Link to={`/research?ticker=${r.ticker}`} className="font-semibold text-indigo-700 hover:underline">{r.ticker}</Link><div className="max-w-[14rem] truncate text-gray-600">{(r.name ?? r.ticker).split(' - ')[0]}</div></td>
      <td className={tx}>{r.strategy_name}<div className="text-gray-600">{MODULE[r.module] ?? r.module}, {r.h} sessions</div></td>
      <td className={tx}><Stamp k={r.strategy} /><div className="mt-0.5 text-gray-600">{r.state}</div></td>
      <td className={td}>{price(r.trigger ?? r.entry)}<div className="text-gray-600">{r.trigger != null ? 'when it trades there' : r.entry != null ? 'last close' : ''}</div></td>
      <td className={td}>{price(r.stop)}</td><td className={td}>{price(r.target)}</td>
      <td className={td} title={v ? `${v.what}. ${v.limits}` : undefined}>{v?.net == null ? '—' : signedPct(v.net, 1)}{v?.cases != null && <div className="text-gray-600">{v.cases.toLocaleString()} cases</div>}</td>
    </tr>
  )
}

/** Tonight's opportunities for each kind of trader. Nothing new is invented here: every line comes from a list elsewhere. */
export function ByTrader() {
  const { data: d, error, loading } = useAsync(register.page, []), [who, setWho] = useState('swing'), [side, setSide] = useState<'buy' | 'short' | 'ask'>('buy')
  if (error) return <ErrorBanner message={error} />
  if (loading || !d) return <Spinner />
  if (!d.available) return <Empty message="Not built yet. It is made every evening after the board." />
  const t = d.traders.find((x) => x.key === who) ?? d.traders[0], by = new Map((Array.isArray(d.rows) ? d.rows : Object.values(d.rows)).map((r) => [r.id, r])), rows = t.sides[side].ids.flatMap((i) => by.get(i) ?? [])
  const s = d.shorts
  return (
    <div className="space-y-4 text-sm text-gray-700">
      <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">{Object.values(d.states).reduce((a, b) => a + b, 0).toLocaleString()} opportunities in {d.summary.stocks} stocks for {day(d.for)}</h3>
        <p className="mt-1 max-w-3xl">All lists of this app in one register, {d.recorded ? 'written down before the open' : 'not written down before the open, so this evening does not count as a record'}. {d.summary.several} stocks are named in several places, {d.summary.both_sides} as buy and as short. No plan here is validated: the past tests are inconclusive or missing, and the record going forward has {d.evenings} {d.evenings === 1 ? 'evening' : 'evenings'}.</p>
        {d.faults.length > 0 && <p className="mt-2 text-red-700">Problems: {d.faults.join('; ')}</p>}
      </Card>
      <div className="flex flex-wrap items-end gap-3"><Choose label="Trader" value={who} onChange={setWho} options={d.traders.map((x) => [x.key, `${x.name} (${x.span})`] as [string, string])} />
        <Choose label="Side" value={side} onChange={setSide} options={[['buy', `Buys (${t.sides.buy.count})`], ['short', `Shorts (${t.sides.short.count})`], ['ask', `Shorts to ask a broker about (${t.sides.ask.count})`]]} /></div>
      <Box title={t.name} text={<>{t.rule} Measured against {t.benchmark}.{t.missing.length > 0 && ` ${t.missing.join(' ')}`}</>}>
        {t.abstains ? <p>Nothing is offered tonight. {t.abstains_why}</p> : rows.length ? <div className="overflow-x-auto"><table className="w-full"><Head cols={[['Stock', true], ['Why', true], ['Evidence', true], ['Entry'], ['Stop'], ['Target'], ['Past average after costs']]} /><tbody>{rows.map((r) => <Row key={r.id} r={r} />)}</tbody></table></div> : <p>None on this side tonight.</p>}
        {side === 'ask' && rows.length > 0 && <p className="mt-2">Nobody has confirmed that these shares can be borrowed. They are not trades until a broker does.</p>}
        {rows.length > 0 && <p className="mt-2 text-gray-600">{d.order}{rows.length < t.sides[side].count && ` The first ${rows.length} of ${t.sides[side].count} are shown.`}</p>}
        {t.left_out.length > 0 && <p className="mt-2 text-gray-600">Left out: {t.left_out.map((x) => `${x.count} because ${x.why}`).join('; ')}.</p>}
      </Box>
      <Box title="Shorts: what the numbers mean" text={s.no_limit}>
        <p>{s.identified} named. Shares to borrow: {s.probably_easy} probably easy, {s.unknown} unknown, {s.hard} probably hard, {s.confirmed} confirmed by a lender ({s.basis}). Filled in simulation: {s.modeled_fills}. Held in simulated accounts: {s.paper_positions}. Real positions: {s.real_positions}; this app cannot trade.</p>
      </Box>
    </div>
  )
}

const KIND: [string, string][] = [['', 'All'], ['conflict', 'Buy and short at once'], ['other_horizons', 'Other side, other time'], ['agree', 'Different reasons agree'], ['same_reason', 'Same reason repeated'], ['one_view', 'One view']]
function Stock({ r }: { r: StockRow }) {
  const [open, setOpen] = useState(false)
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-2"><Link to={`/research?ticker=${r.ticker}`} className="font-semibold text-indigo-700 hover:underline">{r.ticker}</Link><span>{(r.name ?? r.ticker).split(' - ')[0]}</span>{r.sides.map((s) => <span key={s}>{sideBadge(s)}</span>)}<span className="text-gray-600">{r.industry}</span>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="ml-auto font-medium text-indigo-700 hover:underline">{open ? 'Less' : 'Details'}</button></div>
      <p className="mt-1">{r.words}</p>
      {open && <div className="mt-2 space-y-3">
        <div className="overflow-x-auto"><table className="w-full"><Head cols={[['From', true], ['Side', true], ['Held', true], ['Evidence', true], ['State', true], ['Entry'], ['Stop'], ['Target']]} /><tbody>{r.views.map((v) => <tr key={v.id} className="border-t border-gray-100"><td className={tx}>{MODULE[v.module] ?? v.module}: {v.name}</td><td className={tx}>{SIDE[v.side] ?? v.side}</td><td className={tx}>{v.h}</td><td className={tx}><Badge tone={TONE[v.history]}>{v.history}</Badge></td><td className={tx}>{v.state}</td><td className={td}>{price(v.trigger ?? v.entry)}</td><td className={td}>{price(v.stop)}</td><td className={td}>{price(v.target)}</td></tr>)}</tbody></table></div>
        <ul className="list-disc pl-5">{r.says.map((x) => <li key={x.family + x.says}>{x.family}: {x.says}</li>)}{Object.values(r.elsewhere).map((x) => <li key={x}>{x}</li>)}</ul>
        {r.borrow && <BorrowNote b={r.borrow} />}
        {r.passed_count > 0 && <p className="text-gray-600">Passed over {r.passed_count} times: {r.passed_over.map((x) => `${x.source} (${x.side}): ${x.why}`).join('; ')}</p>}
      </div>}
    </li>
  )
}

export function ByStock() {
  const [kind, setKind] = useState('conflict'), [q, setQ] = useState(''), { data: d, error } = useAsync(() => register.stocks(kind, q), [kind, q])
  return (
    <div className="space-y-4 text-sm text-gray-700">
      <Box title="What the whole app says about one stock" text="Two lists built on the same reason count once. Where one list says buy and another short over the same time, both are shown and neither is picked.">
        <div className="flex flex-wrap items-end gap-3"><Choose label="Show" value={kind} onChange={setKind} options={KIND.map(([k, l]) => [k, d?.summary?.[k] != null ? `${l} (${d.summary[k]})` : l] as [string, string])} />
          <input type="search" aria-label="Find a stock" placeholder="Ticker or company" value={q} onChange={(e) => setQ(e.target.value)} className="rounded-lg border border-gray-300 bg-white px-3 py-1.5" /></div>
        {error ? <ErrorBanner message={error} /> : !d ? <Spinner /> : !d.available ? <Empty message="Not built yet." /> : d.rows.length ? <ul className="mt-3 divide-y divide-gray-100">{d.rows.map((r) => <Stock key={r.ticker} r={r} />)}</ul> : <Empty message="No stock like that tonight." />}
        {d?.available && d.count > d.rows.length && <p className="mt-2 text-gray-600">The first {d.rows.length} of {d.count}.</p>}
      </Box>
    </div>
  )
}

export function LookingBack() {
  const { data: d, error, loading } = useAsync(register.review, [])
  if (error) return <ErrorBanner message={error} />
  if (loading || !d) return <Spinner />
  if (!d.available) return <Empty message="Not built yet." />
  const SPAN = [5, 21]
  return (
    <div className="space-y-4 text-sm text-gray-700">
      <Box title="What became of earlier leads" text={`Leads written down since ${day(d.since)}, as if each had been entered at the next open and held for its time or until now, after costs. ${d.note}`}>
        <div className="overflow-x-auto"><table className="w-full"><Head cols={[['List', true], ['Side', true], ['Leads'], ['Evenings'], ['Time is over'], ['Gained'], ['Average'], ['Against S&P 500'], ['Worst'], ['Best'], ['Most often wrong because', true]]} /><tbody>{d.table.map((r) => <tr key={r.module + r.side} className="border-t border-gray-100"><td className={tx}>{MODULE[r.module] ?? r.module}</td><td className={tx}>{r.side === 'buy' ? 'Buy' : 'Short'}</td><td className={td}>{r.leads.toLocaleString()}</td><td className={td}>{r.evenings}</td><td className={td}>{r.over}</td><td className={td}>{pct(r.won, 0)}</td><td className={td}>{signedPct(r.ret, 1)}</td><td className={td}>{r.ahead == null ? '—' : signedPct(r.ahead, 1)}</td><td className={td}>{signedPct(r.worst, 0)}</td><td className={td}>{signedPct(r.best, 0)}</td><td className={tx}>{Object.entries(r.why)[0]?.join(', ') ?? '—'}</td></tr>)}</tbody></table></div>
      </Box>
      <div className="grid gap-4 xl:grid-cols-2">
        <Box title="Best"><table className="w-full"><Head cols={[['Stock', true], ['Evening', true], ['From', true], ['Result']]} /><tbody>{d.best.map((r) => <tr key={r.ticker + r.as_of + r.side} className="border-t border-gray-100"><td className={tx}>{r.ticker} {sideBadge(r.side)}</td><td className={tx}>{day(r.as_of)}</td><td className={tx}>{r.modules.map((m) => MODULE[m] ?? m).join(', ')}</td><td className={td}>{signedPct(r.ret, 0)}</td></tr>)}</tbody></table></Box>
        <Box title="Worst"><table className="w-full"><Head cols={[['Stock', true], ['Evening', true], ['Why', true], ['Result']]} /><tbody>{d.lost.map((r) => <tr key={r.ticker + r.as_of + r.side} className="border-t border-gray-100"><td className={tx}>{r.ticker} {sideBadge(r.side)}</td><td className={tx}>{day(r.as_of)}</td><td className={tx}>{r.cause}</td><td className={td}>{signedPct(r.ret, 0)}</td></tr>)}</tbody></table></Box>
      </div>
      <Box title="Large moves we missed or caught" text={SPAN.filter((h) => d.big[h]).map((h) => `Over ${h} sessions a move counts from ${pct(d.big[h].least, 0)} and ${d.big[h].swings} times the stock's own swings.`).join(' ')}>
        <div className="grid gap-x-8 gap-y-3 lg:grid-cols-2">{SPAN.map((h) => <table key={h} className="w-full"><Head cols={[[`${h} sessions`, true], ['Up'], ['Down']]} /><tbody>{[...new Set(d.missed_counts.filter((x) => x.h === h).map((x) => x.where))].map((w) => <tr key={w} className="border-t border-gray-100"><td className={tx}>{w}</td>{['buy', 'short'].map((s) => <td key={s} className={td}>{d.missed_counts.find((x) => x.h === h && x.side === s && x.where === w)?.count ?? 0}</td>)}</tr>)}</tbody></table>)}</div>
        <details className="mt-3"><summary className="cursor-pointer font-medium text-gray-900">The {d.missed.length} largest</summary><div className="mt-2 overflow-x-auto"><table className="w-full"><Head cols={[['Stock', true], ['Since', true], ['Move'], ['What we had', true]]} /><tbody>{d.missed.map((r) => <tr key={r.ticker + r.h + r.side} className="border-t border-gray-100"><td className={tx}>{r.ticker} <span className="text-gray-600">{(r.name ?? r.ticker).split(' - ')[0]}</span></td><td className={tx}>{day(r.since)}</td><td className={td}>{signedPct(r.move, 0)}</td><td className={tx}>{r.where}{r.why && `: ${r.why}`}</td></tr>)}</tbody></table></div></details>
      </Box>
    </div>
  )
}

const line = (t: Test) => [t.periods, t.n != null && `${t.n.toLocaleString()} trades`, t.net != null && `${signedPct(t.net, 1)} a trade after costs`, t.gross != null && `${signedPct(t.gross, 1)} before costs`, t.ahead != null && `${signedPct(t.ahead, 1)} against the market`, t.a_year != null && `${signedPct(t.a_year, 1)} a year`, t.worst != null && `worst trade ${signedPct(t.worst, 0)}`, t.worst_fall != null && `worst fall ${signedPct(t.worst_fall, 0)}`, t.worst_case].filter(Boolean).join('; ')
const Tests = ({ rows, title }: { rows: Test[]; title: string }) => rows.length === 0 ? null : (
  <div className="mt-3"><h4 className="font-semibold text-gray-900">{title}</h4><ul className="mt-1 space-y-2">{rows.map((t) => <li key={t.what + t.source}><b className="font-medium text-gray-900">{t.what}: {t.verdict}.</b> {line(t)}. {t.limits?.join(' ')}{t.differs && t.differs.length > 0 && ` It is another plan: ${t.differs.join(', ')} differ.`} <span className="text-gray-600">{t.source}</span></li>)}</ul></div>
)

export function StrategyEvidenceTab() {
  const { data: d, error, loading } = useAsync(register.evidence, []), [pick, setPick] = useState(''), [q, setQ] = useState(''), [open, setOpen] = useState<string | null>(null)
  if (error) return <ErrorBanner message={error} />
  if (loading || !d) return <Spinner />
  if (!d.available) return <Empty message="Not built yet." />
  const rows = d.strategies.filter((s) => (!pick || s.history === pick || s.forward.class === pick) && (!q || `${s.name} ${s.module}`.toLowerCase().includes(q.toLowerCase())))
  return (
    <div className="space-y-4 text-sm text-gray-700">
      <Box title={`${d.strategies.length} exact plans, ${d.validated} validated`} text="One place for what is known about each plan that can name a stock. A test of a similar plan never counts as a test of this one. These words mean the same on every page:">
        <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[14rem_1fr]">{Object.entries(d.words).map(([k, w]) => <div key={k} className="contents"><dt className="font-medium text-gray-900">{w.name} ({d.history[k] ?? d.forward[k] ?? 0})</dt><dd>{w.means}</dd></div>)}</dl>
      </Box>
      <div className="flex flex-wrap items-end gap-3"><Choose label="Class" value={pick} onChange={setPick} options={[['', 'All'], ...Object.entries(d.words).filter(([k]) => d.history[k] || d.forward[k]).map(([k, w]) => [k, `${w.name} (${d.history[k] ?? d.forward[k]})`] as [string, string])]} />
        <input type="search" aria-label="Find a strategy" placeholder="Find a strategy" value={q} onChange={(e) => setQ(e.target.value)} className="rounded-lg border border-gray-300 bg-white px-3 py-1.5" /></div>
      <Card className="divide-y divide-gray-100 px-5">{rows.map((s) => <div key={s.key} className="py-3">
        <div className="flex flex-wrap items-center gap-2"><b className="font-semibold text-gray-900">{s.name}</b><Badge tone={s.side === 'buy' ? 'green' : s.side === 'short' ? 'red' : 'gray'}>{s.side}</Badge><Badge tone={TONE[s.history]}>{s.history_words}</Badge><span className="text-gray-600">{MODULE[s.module] ?? s.module}; {s.forward.words?.toLowerCase() ?? "not followed"}{!!s.forward.genuine_evenings && `, ${s.forward.genuine_evenings} ${s.forward.genuine_evenings === 1 ? 'evening' : 'evenings'} in time`}</span>
          <button type="button" aria-expanded={open === s.key} onClick={() => setOpen(open === s.key ? null : s.key)} className="ml-auto font-medium text-indigo-700 hover:underline">{open === s.key ? 'Less' : 'Details'}</button></div>
        {open === s.key && <div className="mt-2"><p>{s.hypothesis}</p><dl className="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-[8rem_1fr]">{Object.entries(s.plan).filter(([k, v]) => k !== 'version' && v).map(([k, v]) => <div key={k} className="contents"><dt className="text-gray-600">{k[0].toUpperCase() + k.slice(1)}</dt><dd>{v}</dd></div>)}</dl>
          <Tests rows={s.tests} title="Tests of this plan" /><Tests rows={s.context} title="Tests of something similar" />{s.limits.length > 0 && <p className="mt-2">{s.limits.join(' ')}</p>}</div>}
      </div>)}{rows.length === 0 && <Empty message="No strategy matches." />}</Card>
    </div>
  )
}

/** What is known about borrowing one stock, asked from the register. */
export function BorrowOf({ t }: { t: string }) {
  const { data } = useAsync(() => register.stocks('', t), [t]), b = data?.rows?.find((r) => r.ticker === t)?.borrow
  return b ? <BorrowNote b={b} /> : null
}

const pp = (v: number) => `${v >= 0 ? '+' : ''}${(v * 100).toFixed(2)}`
/** Size against strength: who carries the S&P 500 fund because it is large, and who because it is strong. */
export function SizeOrStrength() {
  const { data: d, error } = useAsync(register.contribution, []), [kind, setKind] = useState('')
  if (error) return <ErrorBanner message={error} />
  if (!d) return <Spinner />
  if (!d.available) return null
  const KINDS: Record<string, string> = { lasting: 'Ahead in all three months', new: 'New this month', fading: 'Fading', behind: 'Behind in all three months', mixed: 'Mixed' }
  const rows = d.rows.filter((r) => !kind || r.kind === kind).sort((a, b) => b.beyond - a.beyond)
  return (
    <div className="text-sm text-gray-700"><Box title="Because it is large, or because it is strong?" text={`The S&P 500 fund over 63 sessions to ${day(d.as_of)}. Fair share: what the stock would have given had it only moved with the index. Beyond it: its own strength, in percentage points of the index.`}>
      <ul className="list-disc pl-5">{d.words.map((w) => <li key={w}>{w}</li>)}</ul>
      <div className="my-3"><Choose label="Show" value={kind} onChange={setKind} options={[['', 'All'], ...Object.entries(KINDS)] as [string, string][]} /></div>
      <div className="max-h-[32rem] overflow-auto"><table className="w-full"><Head cols={[['Stock', true], ['Weight'], ['Return'], ['Gave the index'], ['Fair share'], ['Beyond it'], ['This month'], ['Month before'], ['Before that'], ['Kind', true]]} /><tbody>{rows.map((r) => <tr key={r.ticker} className="border-t border-gray-100"><td className={tx}><Link to={`/research?ticker=${r.ticker}`} className="font-semibold text-indigo-700 hover:underline">{r.ticker}</Link> <span className="text-gray-600">{r.name}</span></td><td className={td}>{pct(r.weight, 1)}</td><td className={td}>{signedPct(r.ret, 0)}</td><td className={td}>{pp(r.contribution)}</td><td className={td}>{pp(r.fair)}</td><td className={td}>{pp(r.beyond)}</td>{r.months.map((m, i) => <td key={i} className={td}>{pp(m)}</td>)}<td className={tx}>{KINDS[r.kind]}</td></tr>)}</tbody></table></div>
      <p className="mt-2 text-gray-600">{d.note}</p>
    </Box></div>
  )
}

const WHAT: Record<string, string> = { board: "The board's order", momentum: 'Momentum', strength: 'Three-month strength', calm: 'Calm stocks', wild: 'Wild stocks', dollars: 'Most traded' }
const P2 = ['early', 'late'] as const, YEARS = { early: '2017 to 2020', late: '2021 to 2026' }
const est = (e: { mean: number; low: number; high: number } | [number, number, number, number] | null, f: (v: number) => string) => { if (!e) return '—'; const [m, l, h] = Array.isArray(e) ? e : [e.mean, e.low, e.high]; return `${f(m)} (${f(l)} to ${f(h)})` }
/** The small studies of phase 10. */
export function Studies() {
  const { data: d, error } = useAsync(register.studies, []), [side, setSide] = useState('buy')
  if (error) return <ErrorBanner message={error} />
  if (!d) return <Spinner />
  if (!d.available) return null
  const s = d.sides[side], three = (v: number) => v.toFixed(4)
  return (
    <div className="mt-4 space-y-4 text-sm text-gray-700">
      <Box title={`Phase 10: ${d.hypotheses.length} questions, ${d.hypotheses.filter((h) => h.holds).length} held`} text="Written down before the first result. An answer holds only when its range is above zero in both periods after correcting for the number of questions. Both periods had been looked at before, so even then it is a reason to follow it, not proof.">
        <ul className="list-disc pl-5">{d.words.map((w) => <li key={w}>{w}</li>)}</ul>
        <div className="mt-3 overflow-x-auto"><table className="w-full"><Head cols={[['Question', true], ['First period'], ['Second period'], ['Chance of luck'], ['', true]]} /><tbody>{d.hypotheses.map((h) => { const f = h.n <= 4 ? (v: number) => signedPct(v, 2) : three; return <tr key={h.n} className="border-t border-gray-100"><td className={tx}>{h.what}</td><td className={td}>{est(h.early, f)}</td><td className={td}>{est(h.late, f)}</td><td className={td}>{h.chance < 0.01 ? 'under 1%' : pct(h.chance, 0)}</td><td className={tx}>{h.holds ? <Badge tone="green">held</Badge> : <Badge>did not hold</Badge>}</td></tr> })}</tbody></table></div>
        <p className="mt-2 text-gray-600">Questions 1 to 4 in points a trade; the others as a correlation with what size, momentum, strength or swings do not already explain.</p>
      </Box>
      <Box title="Does the board's order pick better ones?" text="The best fifth of each day by several orders, held 21 sessions, after costs, against the average stock over the same days. Random: the range of 200 blind picks.">
        <Choose label="Side" value={side} onChange={setSide} options={[['buy', 'Buys'], ['short', 'Shorts']]} />
        <div className="mt-3 grid gap-x-8 gap-y-4 xl:grid-cols-2"><table className="w-full"><Head cols={[['Picked by', true], [YEARS.early], [YEARS.late]]} /><tbody>
          <tr className="border-t border-gray-100"><td className={tx}>Everything on the board</td>{P2.map((p) => <td key={p} className={td}>{signedPct(s.eligible[p], 2)}</td>)}</tr>
          <tr className="border-t border-gray-100"><td className={tx}>Random</td>{P2.map((p) => <td key={p} className={td}>{signedPct(s.random[p][0], 2)} to {signedPct(s.random[p][2], 2)}</td>)}</tr>
          {Object.entries(s.picked).map(([k, v]) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{WHAT[k] ?? k}</td>{P2.map((p) => <td key={p} className={td}>{signedPct(v[p], 2)}</td>)}</tr>)}</tbody></table>
          <div className="overflow-x-auto"><table className="w-full"><Head cols={[["Fifth by the board's order, since 2021", true], ['Gained'], ['Gains'], ['Losses'], ['Costs'], ['Net'], ['One in ten worse than']]} /><tbody>{s.fifths.map((f) => <tr key={f.fifth} className="border-t border-gray-100"><td className={tx}>{f.fifth === 1 ? 'Best' : f.fifth === 5 ? 'Last' : f.fifth}</td><td className={td}>{pct(f.late.won, 0)}</td><td className={td}>{signedPct(f.late.gains, 1)}</td><td className={td}>{signedPct(-f.late.losses, 1)}</td><td className={td}>{signedPct(-f.late.costs, 2)}</td><td className={td}>{signedPct(f.late.net, 2)}</td><td className={td}>{signedPct(f.late.range[0], 0)}</td></tr>)}</tbody></table></div></div>
      </Box>
      <Box title="Lists of 20 a day for large moves" text="A large move: a close 20% away from the next open within 21 sessions, either way. Since 2021.">
        <div className="overflow-x-auto"><table className="w-full"><Head cols={[['List', true], ['Made it'], ['All stocks'], ['Of all large moves found'], ['Sessions until then'], ['Went up first'], ['Best close'], ['Worst close'], ['Bought: net'], ['Sold short: net']]} /><tbody>{Object.entries(d.lists).map(([k, x]) => { const l = x.late; return <tr key={k} className="border-t border-gray-100"><td className={tx}>{k[0].toUpperCase() + k.slice(1)}</td><td className={td}>{pct(l.large, 0)}</td><td className={td}>{pct(l.usual, 0)}</td><td className={td}>{pct(l.found_of_all, 1)}</td><td className={td}>{l.sessions_to_move}</td><td className={td}>{pct(l.up_first, 0)}</td><td className={td}>{signedPct(l.best_close, 0)}</td><td className={td}>{signedPct(l.worst_close, 0)}</td><td className={td}>{signedPct(l.net, 1)}</td><td className={td}>{signedPct(l.short_net, 1)}</td></tr> })}</tbody></table></div>
        <p className="mt-2 text-gray-600">{d.later}</p>
      </Box>
    </div>
  )
}
