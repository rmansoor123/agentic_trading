import { Fragment, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type BoardResponse, type Est, type LeadRow } from '../lib/api'
import { mktcap, pct, signedPct, usd } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { Box, Cap, Choose, Head, td, tx } from './Research'
import { Five, FitMark, Followed, Whole } from './BoardPortfolio'
import { Badge, Card, Empty, ErrorBanner, Spinner } from './ui'

const TONE: Record<string, 'green' | 'red' | 'amber' | 'gray' | 'indigo'> = { validated: 'green', paper: 'indigo', research: 'amber', observation: 'gray', invalidated: 'red' }
const MEANS: Record<string, string> = {
  observation: 'It fits a category, but fewer than two engines support it or one speaks against it.',
  research: 'Two or more engines support it and none speaks against it. Past cases of this strategy have not paid in both test periods, or the entry is not good now.',
  paper: 'Also, past cases of exactly this strategy, same kind, side, holding time and plan, made money after costs on average in both test periods. All of them are buys, and since 2021 all did worse than the average stock. So follow it on paper, not with money.',
  validated: 'Also, the past gain is beyond luck, and its paper trades meet every line of a checklist: at least 60 finished evenings, 100 closed trades and 30 independent cases, money made after costs, ahead of the average stock. The program never gives this label by itself: that is switched off, and a person decides. Nothing has reached this yet.',
  invalidated: 'Its stop was touched or its wave failed.',
}
const PERSONAS: [string, string][] = [['all', 'All'], ['swing', 'Swing, 5 to 10 sessions'], ['momentum', 'Momentum, 21 to 42'], ['position', 'Position, 63']]
const day = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
const n0 = (x: number) => Math.round(x)

const VIEW_TEXT: Record<string, string> = {
  ready: 'The entry is possible at the next open.', approaching: 'Close to its breakout, too far from its average, or reporting earnings first.',
  forming: 'Something may be starting. There is no entry yet.', gone: 'Getting worse, or the idea is broken. Nothing to enter.',
}
const TURN: Record<string, string> = { strength: 'turning from weak to strong', expansion: 'moving out of a quiet spell', buying: 'selling turning to buying', recovery: 'recovering its pace', group: 'its group is turning up' }

const READY: Record<string, 'green' | 'red' | 'amber' | 'gray' | 'indigo'> = { ready: 'green', approaching: 'indigo', forming: 'gray', 'reports first': 'amber', 'too extended': 'amber', deteriorating: 'red', expired: 'gray', invalidated: 'red' }

function Evidence({ d, r }: { d: BoardResponse; r: LeadRow }) {
  const e = d.evidence[`${r.kind}|${r.side}|${r.h}`]
  if (!e) return <p className="text-gray-600">No past cases were measured.</p>
  const P = ['early', 'late'] as const, sure = (x: Est | undefined) => (x ? <>{signedPct(x[0], 2)} <span className="text-gray-500">({signedPct(x[1], 1)} to {signedPct(x[2], 1)})</span></> : '—')
  const line = (name: string, f: (p: 'early' | 'late') => React.ReactNode) => <tr className="border-t border-gray-100"><td className={tx}>{name}</td>{P.map((p) => <td key={p} className={td}>{f(p)}</td>)}</tr>
  return (
    <div className="overflow-x-auto"><table className="w-full">
      <Head cols={[['After costs, a trade', true], ['2017 to 2020'], ['2021 to 2026']]} />
      <tbody>{line('With this plan', (p) => sure(e[p].net_sure))}{line(`Held ${r.h} sessions, no stop`, (p) => sure(e.held[p].sure))}{line('Against the average stock', (p) => sure(e[p].ex_sure))}
        {line('Trades', (p) => e[p].trades?.toLocaleString() ?? '—')}{line('Won', (p) => (e[p].won == null ? '—' : pct(e[p].won!, 0)))}{line('Average win, average loss', (p) => (e[p].gain == null || e[p].loss == null ? '—' : `${signedPct(e[p].gain!, 1)}, ${signedPct(e[p].loss!, 1)}`))}
        {line('Reached target, stopped', (p) => (e[p].target == null ? '—' : `${pct(e[p].target!, 0)}, ${pct(e[p].stopped ?? 0, 0)}`))}{line('Worst 5% of trades', (p) => (e[p].tail == null ? '—' : signedPct(e[p].tail!, 1)))}
      </tbody></table></div>
  )
}

function Detail({ d, r }: { d: BoardResponse; r: LeadRow }) {
  const p = r.plan, buy = r.side === 'buy', li = (xs: string[], empty: string) => (xs.length ? <ul className="mt-1 list-disc space-y-1 pl-5">{xs.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="mt-1">{empty}</p>)
  const H = ({ children }: { children: React.ReactNode }) => <h4 className="font-semibold text-gray-900">{children}</h4>
  return (
    <div className="grid gap-x-8 gap-y-5 bg-gray-50 p-5 text-sm text-gray-700 lg:grid-cols-2">
      {r.portfolio && <Five d={d} r={r} />}
      <div><H>Why now</H><p className="mt-1">{d.kinds[r.kind].why}.</p>{li(r.for, 'Nothing beyond the category itself.')}</div>
      <div><H>What speaks against it</H>{li(r.against, 'Nothing on this board.')}{r.why_not.length > 0 && <p className="mt-2">{r.class === 'paper' ? 'Not validated' : 'Not a higher class'}: {r.why_not.join('; ')}.</p>}
        {r.class === 'paper' && d.checks[r.strategy] && <details className="mt-2"><summary className="cursor-pointer text-indigo-700">What it still needs</summary><table className="mt-1 w-full"><tbody>{d.checks[r.strategy].map((c) => <tr key={c.what} className="border-t border-gray-100"><td className={tx}>{c.what}</td><td className={tx}>{c.needed}</td><td className={`${tx} ${c.ok ? 'text-emerald-700' : 'text-gray-700'}`}>{c.have}</td></tr>)}</tbody></table></details>}</div>
      <div><H>Why it is ranked here</H>
        <p className="mt-1">{r.of ? <>{r.rank} of {r.of} tonight among {d.kinds[r.kind].name.toLowerCase()} {buy ? 'buys' : 'shorts'} over {r.h} sessions. {r.why_rank}.</> : 'Not compared.'}</p>
        <p className="mt-1 text-gray-600">The order goes by evidence, then readiness, then the engines. {d.conditions_found.usable ? '' : `None of the ${d.conditions_found.tested} ideas tested in Phase 8 was good enough to change it, so the market and group below are context.`}</p></div>
      <div><H>Market, group and stock</H>{r.regime && d.regime ? <>
        <p className="mt-1">Market: {d.regime.market.state}{d.regime.market.forming ? ` for ${d.regime.market.sessions} ${d.regime.market.sessions === 1 ? 'session' : 'sessions'}, not confirmed` : ''}. Group: {r.regime.group}. Stock: {r.regime.form}{r.regime.turns.length > 0 && `, ${r.regime.turns.map((t) => TURN[t]).join(', ')}`}.</p>
        <p className="mt-1">Over three months {signedPct(r.regime.ahead, 1)} against the S&amp;P 500 and {signedPct(r.regime.own, 1)} against its industry{r.regime.faster ? ', and gaining pace' : ''}.</p>
        {r.like_now.length > 0 && <table className="mt-2 w-full"><Head cols={[['Past cases, after costs', true], ['2017 to 2020'], ['2021 to 2026']]} /><tbody>{r.like_now.map((c) => <tr key={c.what} className="border-t border-gray-100"><td className={tx}>{c.what === 'market' ? 'Market' : 'Group'} {c.state}{c.poor && <span className="text-red-700">, lost in both</span>}</td>{[c.early, c.late].map((x, i) => <td key={i} className={td}>{x[0] < 30 || x[1] == null ? `only ${x[0]} cases` : <>{signedPct(x[1], 1)} <span className="text-gray-500">({x[0].toLocaleString()})</span></>}</td>)}</tr>)}</tbody></table>}
        {r.conditions.map((c) => <p key={c.n} className="mt-2">Tested: {c.words[0].toLowerCase() + c.words.slice(1)}. {c.met ? 'This holds tonight' : 'This does not hold tonight'}, but it did not make past trades dependably better.</p>)}</> : <p className="mt-1">Not worked out tonight.</p>}</div>
      <div><H>Where it stands</H>
        <p className="mt-1"><Badge tone={READY[r.ready] ?? 'gray'}>{d.readiness[r.ready] ?? Cap(r.ready)}</Badge> {r.first && r.first !== d.as_of ? <>First seen {day(r.first)}{r.rebuilt ? ', worked out afterwards from past data' : ''}. Since then {r.change === 'unchanged' ? 'about the same' : r.change}.</> : r.id ? 'New tonight.' : 'Not an opportunity the paper trades follow.'}</p>
        {r.why_changed && r.first !== d.as_of && <p className="mt-1">{r.why_changed}.</p>}
        {r.first && r.first !== d.as_of && <p className="mt-1">The past cases were bought on the first evening and sold by {day(r.until)}. Buying now is a later entry, which was not what the numbers below measured.</p>}
        {r.report && <p className="mt-1">Expected to report earnings on {day(r.report)}.</p>}
        <p className="mt-2">{r.paper ? <>Paper trade: {r.paper.status}{r.paper.fill != null ? `, bought at ${usd(r.paper.fill, 2)} after a close of ${usd(r.paper.signal ?? 0, 2)}`.replace('bought', buy ? 'bought' : 'sold short') : ''}{r.paper.ret != null ? `, ${signedPct(r.paper.ret, 1)} before costs after ${r.paper.days} ${r.paper.days === 1 ? 'session' : 'sessions'}` : ''}.</> : r.id && !r.rebuilt ? `Paper trade: ${r.next_order.shares.toLocaleString()} shares ordered for ${day(d.trade_date)}.` : 'No paper trade: it was there before the paper trades began, or cannot be traded now.'}</p></div>
      <div><H>{r.order.original && r.first !== d.as_of ? 'If you enter now, in tonight\u2019s prices' : 'Plan, in tonight\u2019s prices'}</H>
        <dl className="tnum mt-1 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt>Entry</dt><dd>Next open, if it is between {usd(p.zone[0], 2)} and {usd(p.zone[1], 2)}</dd>
          <dt>Wrong if</dt><dd>It touches {usd(p.stop, 2)} ({signedPct(buy ? -p.risk : p.risk, 1)})</dd>
          <dt>Target</dt><dd>{usd(p.target, 2)} ({signedPct(buy ? p.gain : -p.gain, 1)}), 1.5 usual moves for {r.h} sessions</dd>
          <dt>Else</dt><dd>Out at the close of {day(r.until)}{r.first && r.first !== d.as_of ? '' : `, ${r.h} sessions from now`}</dd>
          <dt>Order</dt><dd>{r.order.words.entry}: {r.order.words.entry_rule.toLowerCase()}. Good for {day(r.next_order.until)} only</dd>
          <dt>Size</dt><dd>{Cap(Object.entries(r.sizes).filter(([k]) => k !== 'fitted').map(([k, v]) => `${d.size_words[k][0].toLowerCase()} ${pct(v, 1)}`).join(', '))} of the account. The paper account uses equal dollars, {usd(d.begin)} in all</dd>
          <dt>Gain to risk</dt><dd>{p.ratio?.toFixed(1)} to 1 after costs of {pct(p.cost, 2)}; it must reach the target in {pct(p.needed ?? 0, 0)} of cases to break even</dd>
          <dt>Trades a day</dt><dd>{mktcap(r.dollars)}</dd>
          {!buy && <><dt>Borrowing</dt><dd>{Cap(p.available ?? 'not known')}; ask your broker</dd></>}
        </dl></div>
      {r.order.original && r.first !== d.as_of && <div><H>As first written down</H>
        <dl className="tnum mt-1 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt>Close that evening</dt><dd>{r.order.signal == null ? '—' : usd(r.order.signal, 2)}, {day(r.first!)}</dd>
          <dt>Order given</dt><dd>{r.order.shares.toLocaleString()} shares, {buy ? 'no higher than' : 'no lower than'} {usd(r.order.limit, 2)}, good for {day(r.order.until)}</dd>
          <dt>Simulated fill</dt><dd>{r.paper?.fill != null ? `${usd(r.paper.fill, 2)}${r.paper.session ? ` on ${day(r.paper.session)}` : ''}` : r.paper?.status ?? 'None yet'}</dd>
          <dt>Stop, target</dt><dd>{r.order.stop_at == null ? 'none' : usd(r.order.stop_at, 2)}, {r.order.target_at == null ? 'none' : usd(r.order.target_at, 2)} by that close; measured from the fill</dd>
          <dt>Last close</dt><dd>{usd(r.close, 2)}</dd>
        </dl><p className="mt-1 text-gray-600">This never changes, whatever the price does later.</p></div>}
      <div><H>{`Past cases: ${d.kinds[r.kind].name.toLowerCase()}, ${buy ? 'buys' : 'shorts'}`}</H><div className="mt-1"><Evidence d={d} r={r} /></div></div>
      {r.range && <div><H>How far past cases went</H>
        <p className="mt-1">{r.range.cases.toLocaleString()} past {buy ? 'buys' : 'shorts'} of this kind over {r.h} sessions, {r.range.of}, at tonight&apos;s swings. Half of them at some point reached {usd(r.range.price.for[2], 2)} or better ({signedPct(r.range.for[2], 1)} for the trade) and went {signedPct(r.range.against[2], 1)} against it. At the end half stood between {signedPct(r.range.end[1], 1)} and {signedPct(r.range.end[3], 1)}.</p>
        <table className="mt-2 w-full"><Head cols={[['Price', true], ['Reached before the usual stop'], ['Before a wide stop'], ['Usual days']]} /><tbody>{r.range.goals.filter((g) => g.stop === 'usual').map((g) => { const w = r.range!.goals.find((x) => x.units === g.units && x.stop === 'wide'); return <tr key={g.units} className="border-t border-gray-100"><td className={tx}>{usd(g.price, 2)}</td><td className={td}>{pct(g.share, 0)}{g.forecast ? '' : ' *'}</td><td className={td}>{w ? `${pct(w.share, 0)}${w.forecast ? '' : ' *'}` : '—'}</td><td className={td}>{g.days ?? '—'}</td></tr> })}</tbody></table>
        <p className="mt-1 text-gray-600">* A share of past cases, not a forecast: as a forecast it did not beat the plain average.</p></div>}
      <div><H>The four engines</H>
        <table className="mt-1 w-full"><Head cols={[['Engine', true], ['For this side, of 100'], ['Five sessions ago'], ['Facts known']]} /><tbody>{Object.entries(r.engines).map(([k, e]) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{d.engines[k].name}</td><td className={`${td} ${e.place >= 80 ? 'font-medium text-emerald-700' : e.place <= 20 ? 'text-red-700' : ''}`}>{n0(e.place)}</td><td className={td}>{n0(e.place - e.gain)}</td><td className={td}>{pct(e.cover, 0)}</td></tr>)}</tbody></table>
        <p className="mt-2">Chance of a large move, either way: higher than {n0(r.large)}% of stocks. {Cap(r.wave.type)} wave: {r.wave.state}{r.wave.state !== 'no wave' ? ` for ${r.wave.sessions} ${r.wave.sessions === 1 ? 'session' : 'sessions'}` : ''}.</p></div>
      <div><H>Catalysts and context</H>
        <ul className="mt-1 space-y-1">{r.catalysts.map((c, i) => <li key={i}><span className="text-gray-500">{c.kind}, {day(c.at)}:</span> {c.link ? <a href={c.link} target="_blank" rel="noreferrer" className="text-indigo-700 hover:underline">{c.text}</a> : c.text}</li>)}{!r.catalysts.length && <li>No dated catalyst found.</li>}</ul>
        <p className="mt-2">{r.industry}{r.group ? `, ${r.group}` : ''}.{!d.regime && ` Market ${d.market.state}.`}{r.also.length > 0 && ` Also fits: ${r.also.map((k) => d.kinds[k].name.toLowerCase()).join(', ')}.`}</p>
        {r.alike && <p className="mt-2">After the {r.alike.cases} most similar moments of 2014 to 2020, the middle stock made {signedPct(r.alike.range[1], 1)} in {r.alike.h} sessions; one in ten made less than {signedPct(r.alike.range[0], 1)}, one in ten more than {signedPct(r.alike.range[2], 1)}.</p>}
        <p className="mt-2">Paper trades of this strategy: {r.forward ? `${r.forward.seen} written down on ${r.forward.evenings} ${r.forward.evenings === 1 ? 'evening' : 'evenings'}, ${r.forward.open} open, ${r.forward.closed} closed, ${r.forward.expired} never filled${r.forward.net != null ? `, ${signedPct(r.forward.net, 2)} a trade after costs` : `; results from ${d.needed} finished evenings`}` : 'start with its next new opportunity'}.</p></div>
    </div>
  )
}

function Table({ d, rows, more }: { d: BoardResponse; rows: LeadRow[]; more?: Record<string, number> }) {
  const [open, setOpen] = useState<string | null>(null)
  return (
    <div className="overflow-x-auto"><table className="w-full text-sm"><Head cols={[['Stock', true], ['Opportunity', true], ['Evidence', true], ['Entry', true], ['Group and stock', true], ['First seen', true], ['Sessions'], ['Close'], ['Wrong at'], ['Target'], ['Past trades since 2021, and against the average stock']]} />
      <tbody>{rows.map((r) => { const k = `${r.ticker}|${r.side}|${r.kind}|${r.h}`, e = d.evidence[`${r.kind}|${r.side}|${r.h}`]; return (
        <Fragment key={k}><tr className="border-t border-gray-100">
          <td className={tx}><Link to={`/research?ticker=${encodeURIComponent(r.ticker)}`} className="font-semibold text-indigo-700 hover:underline">{r.ticker}</Link> <span className="text-gray-600">{(r.name ?? '').replace(/ - .*$/, '').slice(0, 26)}</span><br /><button className="text-indigo-700 hover:underline" aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)}>{open === k ? 'Close' : 'Details'}</button></td>
          <td className={tx}>{d.kinds[r.kind].name}{more?.[`${r.ticker}|${r.side}`] ? <span className="text-gray-500"> and {more[`${r.ticker}|${r.side}`]} more</span> : null}<br /><span className="text-gray-500">{r.rank} of {r.of}</span></td><td className={tx}><span className="whitespace-nowrap"><Badge tone={TONE[r.class]}>{d.classes[r.class].replace(' candidate', '')}</Badge></span></td>
          <td className={tx}><span className="whitespace-nowrap"><Badge tone={READY[r.ready] ?? 'gray'}>{d.readiness[r.ready] ?? Cap(r.ready)}</Badge></span><FitMark r={r} /></td><td className={tx}>{r.regime ? <>{Cap(r.regime.group)}<br /><span className="text-gray-500">{Cap(r.regime.form)}{r.wave.state !== 'no wave' ? `, ${r.wave.state}` : ''}</span></> : '—'}</td><td className={tx}>{!r.first ? '—' : r.first === d.as_of ? 'Tonight' : `${day(r.first)}${r.change === 'unchanged' ? '' : `, ${r.change}`}`}</td><td className={td}>{r.h}</td><td className={td}>{usd(r.close, 2)}</td><td className={td}>{usd(r.plan.stop, 2)}</td><td className={td}>{usd(r.plan.target, 2)}</td>
          <td className={td}>{e?.late.net == null ? '—' : signedPct(e.late.net, 2)}{e?.late.ex == null ? '' : <span className="text-gray-500">, {signedPct(e.late.ex, 2)}</span>}</td></tr>
          {open === k && <tr><td colSpan={11} className="p-0"><Detail d={d} r={r} /></td></tr>}</Fragment>) })}</tbody></table></div>
  )
}

/** The opportunity board: what to look at for the next open, why, and how strong the evidence is. */
export function OpportunityBoard() {
  const { data: d, loading, error } = useAsync(() => api.board(), []), [who, setWho] = useState('all'), [kind, setKind] = useState('all'), [when, setWhen] = useState('all'), [view, setView] = useState('ready')
  const rows = useMemo(() => (d?.available ? d.rows.filter((r) => r.kind !== 'watch' && (who === 'all' || r.persona === who) && (kind === 'all' || r.kind === kind) && (when === 'all' || r.first === d.as_of)) : []), [d, who, kind, when])
  // every kind at once: one line a stock, its best class first; the other kinds it fits are one click away
  const [shown, more] = useMemo(() => {
    const mine = rows.filter((r) => r.view === view)
    if (kind !== 'all') return [[...mine].sort((a, b) => a.h - b.h || a.rank - b.rank), {} as Record<string, number>]
    const order = ['validated', 'paper', 'research', 'observation', 'invalidated'], best = new Map<string, LeadRow>(), n: Record<string, number> = {}
    const power = (r: LeadRow) => Object.values(r.engines).filter((e) => e.place >= 80).length * 1000 + Object.values(r.engines).reduce((a, e) => a + e.place, 0)
    mine.forEach((r) => { const k = `${r.ticker}|${r.side}`, b = best.get(k); if (b) n[k] = (n[k] ?? 0) + 1; if (!b || order.indexOf(r.class) - order.indexOf(b.class) < 0 || (r.class === b.class && r.rank < b.rank)) best.set(k, r) })
    return [[...best.values()].sort((a, b) => order.indexOf(a.class) - order.indexOf(b.class) || a.rank - b.rank || power(b) - power(a)), n]
  }, [rows, kind, view])
  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={error} />
  if (!d?.available) return <Empty message="Not built yet. It is made every night after the predictions." />
  const main = d.rows.filter((r) => r.kind !== 'watch'), n = (s: string, c?: string) => new Set(main.filter((r) => r.side === s && (!c || r.class === c)).map((r) => r.ticker)).size, watch = d.rows.filter((r) => r.kind === 'watch')
  const u = d.unique, mon = d.monitor, sides = ['buy', 'short'] as const, paper = d.paper, got = paper.rows.filter((x) => x.closed + x.open + x.expired + x.no_result > 0), started = paper.plans.some((x) => x.opened + x.expired + x.no_result > 0)
  const stocksIn = (v: string) => new Set(rows.filter((r) => r.view === v).map((r) => `${r.ticker}|${r.side}`)).size, reg = d.regime?.market
  const gone = mon.turned.filter((r) => r.change === 'weakening' || r.change === 'exhausted' || r.change === 'invalidated')
  const CH = ['new', 'strengthening', 'unchanged', 'weakening', 'exhausted', 'invalidated']
  return (
    <div className="space-y-4">
      <Card className="p-5 text-sm text-gray-700">
        <h3 className="text-base font-semibold text-gray-900">{n('buy')} buys and {n('short')} shorts for {day(d.trade_date)}</h3>
        <p className="mt-1 max-w-3xl">{n('buy', 'paper') + n('short', 'paper')} are paper-trading candidates, {n('buy', 'validated') + n('short', 'validated') || 'none'} {n('buy', 'validated') + n('short', 'validated') === 1 ? 'is' : 'are'} validated. These are the strongest of each kind. In all {u.buy.stocks} stocks qualify as buys and {u.short.stocks} as shorts, out of {d.stocks.toLocaleString()} looked at after the close of {day(d.as_of)}; some fit several kinds. The best of each kind come first. A rank is a place among tonight&apos;s stocks, not a chance of winning.</p>
        {reg && <p className="mt-2 max-w-3xl">Market: <span className="font-medium text-gray-900">{reg.state}</span>{reg.forming ? `, ${reg.sessions} ${reg.sessions === 1 ? 'session' : 'sessions'} old and not confirmed; before that ${reg.confirmed}` : ` for ${reg.sessions} sessions`}. {reg.words}.</p>}
        {d.missing.length > 0 && <p className="mt-2 max-w-3xl text-amber-800">Missing tonight: {d.missing.join('; ')}. The rest of the board does not depend on it.</p>}
        <div className="mt-3 flex flex-wrap gap-4"><Choose label="Trader" value={who} onChange={setWho} options={PERSONAS} /><Choose label="Show" value={when} onChange={setWhen} options={[['all', 'All'], ['new', 'First seen tonight']]} /></div>
        <div className="mt-3"><Choose label="Kind" value={kind} onChange={setKind} options={[['all', 'All'], ...Object.entries(d.kinds).filter(([k]) => k !== 'watch' && main.some((r) => r.kind === k)).map(([k, v]) => [k, v.name] as [string, string])]} /></div>
      </Card>
      <div className="flex flex-wrap items-center gap-2">{Object.entries(d.views).map(([k, name]) => <button key={k} aria-pressed={k === view} onClick={() => setView(k)} className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${k === view ? 'bg-indigo-600 text-white' : 'bg-white text-gray-700 shadow-sm hover:text-gray-900'}`}>{name} <span className="tnum font-normal">{stocksIn(k)}</span></button>)}<span className="text-sm text-gray-600">{VIEW_TEXT[view]}</span></div>
      {(['buy', 'short'] as const).map((s) => { const q = shown.filter((r) => r.side === s); return (
        <Card key={s} className="p-5"><h3 className="mb-2 text-base font-semibold text-gray-900">{s === 'buy' ? 'Buys' : 'Shorts'} <span className="tnum font-normal text-gray-500">{q.length}</span></h3>
          {s === 'short' && <p className="mb-2 text-sm text-gray-600">A research track of its own. No way of trading shorts has made money in both past periods, so these are to study and follow on paper.</p>}
          {q.length ? <Table d={d} rows={q} more={more} /> : <p className="text-sm text-gray-600">{view === 'ready' ? 'Nothing to enter tonight.' : 'Nothing here tonight.'}</p>}</Card>) })}
      {view === 'forming' && d.turning.length > 0 && <Box title="Beginning to turn tonight" text="First signs of a change, often before it is confirmed. In the past 4 to 7 in 10 were confirmed later, but buying at the first sign did not beat buying similar stocks, so these are for watching.">
        <table className="w-full"><Head cols={[['Change', true], ['Strongest by the engines', true], ['Tonight'], ['Later confirmed'], ['Usual wait, sessions'], ['Against similar stocks since 2021']]} /><tbody>{d.turning.map((t) => <tr key={t.turn} className="border-t border-gray-100 align-top"><td className={tx}>{t.name}</td><td className={tx}>{t.stocks.length ? t.stocks.map((x, i) => <Fragment key={x.ticker}>{i > 0 && ', '}<Link to={`/research?ticker=${encodeURIComponent(x.ticker)}`} title={`${x.name ?? ''}; group ${x.group}`} className="text-indigo-700 hover:underline">{x.ticker}</Link></Fragment>) : 'None'}</td><td className={td}>{t.count}</td><td className={td}>{t.past?.late.confirmed == null ? '—' : pct(t.past.late.confirmed, 0)}</td><td className={td}>{t.past?.late.lead ?? '—'}</td><td className={td}>{t.past?.late.matched ? signedPct(t.past.late.matched[0], 1) : '—'}</td></tr>)}</tbody></table></Box>}
      {view === 'gone' && gone.length > 0 && <Box title="Earlier opportunities that got worse tonight"><table className="w-full"><Head cols={[['Stock', true], ['Opportunity', true], ['Now', true], ['Why', true]]} /><tbody>{gone.map((r) => <tr key={r.id} className="border-t border-gray-100 align-top"><td className={`${tx} whitespace-nowrap`}><Link to={`/research?ticker=${encodeURIComponent(r.ticker)}`} className="text-indigo-700 hover:underline">{r.ticker}</Link>, {r.side}</td><td className={tx}>{d.kinds[r.kind].name}, since {day(r.first)}</td><td className={tx}>{Cap(r.change)}</td><td className={tx}>{r.why}</td></tr>)}</tbody></table></Box>}
      <Box title="What the labels mean"><dl className="space-y-2">{Object.entries(d.classes).map(([k, v]) => <div key={k} className="sm:flex sm:gap-3"><dt className="w-48 shrink-0"><Badge tone={TONE[k]}>{v}</Badge></dt><dd>{MEANS[k]}</dd></div>)}</dl></Box>
      {view === 'forming' && watch.length > 0 && <Box title="Watchlist" text="A wave of up to 63 sessions may be forming. Nothing has happened yet, so there is no trade."><p>{(['buy', 'short'] as const).map((s) => <span key={s} className="mr-6">{s === 'buy' ? 'Upwards' : 'Downwards'}: {watch.filter((r) => r.side === s).map((r, i) => <Fragment key={r.ticker}>{i > 0 && ', '}<Link to={`/research?ticker=${encodeURIComponent(r.ticker)}`} className="text-indigo-700 hover:underline">{r.ticker}</Link></Fragment>)}</span>)}</p></Box>}
      <Box title="How the earlier opportunities are doing" text={`${mon.alive.buy.toLocaleString()} buys and ${mon.alive.short.toLocaleString()} shorts still have time left. Their first record is kept as it was; each evening adds how they stand.`}>
        <table className="w-full"><Head cols={[['', true], ...CH.map((c) => [Cap(c)] as [string])]} /><tbody>{sides.map((s) => <tr key={s} className="border-t border-gray-100"><td className={tx}>{s === 'buy' ? 'Buys' : 'Shorts'}</td>{CH.map((c) => <td key={c} className={td}>{(mon.changes[s]?.[c] ?? 0).toLocaleString()}</td>)}</tr>)}</tbody></table>
        {mon.turned.length > 0 && <table className="mt-4 w-full"><Head cols={[[`Changed tonight${mon.turned_all > mon.turned.length ? `, ${mon.turned.length} of ${mon.turned_all}` : ''}`, true], ['Opportunity', true], ['Now', true], ['Why', true]]} /><tbody>{mon.turned.map((r) => <tr key={r.id} className="border-t border-gray-100 align-top"><td className={`${tx} whitespace-nowrap`}><Link to={`/research?ticker=${encodeURIComponent(r.ticker)}`} className="text-indigo-700 hover:underline">{r.ticker}</Link>, {r.side}</td><td className={tx}>{d.kinds[r.kind].name}, since {day(r.first)}</td><td className={tx}>{Cap(r.change)}</td><td className={tx}>{r.why}</td></tr>)}</tbody></table>}
        {mon.expired.length > 0 && <table className="mt-4 w-full"><Head cols={[[`Paper trades that ended tonight${mon.expired_all > mon.expired.length ? `, ${mon.expired.length} of ${mon.expired_all}` : ''}`, true], ['Opportunity', true], ['How', true], ['Made, after costs']]} /><tbody>{mon.expired.map((r) => <tr key={r.id} className="border-t border-gray-100"><td className={tx}>{r.ticker}, {r.side}</td><td className={tx}>{d.kinds[r.kind].name}, since {day(r.first)}</td><td className={tx}>{Cap(r.note || r.what)}</td><td className={td}>{r.net == null ? '—' : signedPct(r.net, 1)}</td></tr>)}</tbody></table>}</Box>
      {paper.portfolio && Object.keys(paper.portfolio.accounts).length > 0 && <Whole d={d} p={paper.portfolio} />}
      {paper.followed && Object.keys(paper.followed).length > 0 && <Followed f={paper.followed} />}
      {(paper.faults?.length ?? 0) > 0 && <Card className="p-5 text-sm text-amber-800"><h3 className="font-semibold">A paper book does not add up</h3><ul className="mt-1 list-disc pl-5">{paper.faults!.map((x) => <li key={x}>{x}</li>)}</ul><p className="mt-1">Nothing is added to it until this is solved. The opportunities above do not depend on it.</p></Card>}
      <Box title="Paper trades" text={`Every new opportunity is written down with its order before the next open, and never changed. ${paper.evenings} ${paper.evenings === 1 ? 'evening' : 'evenings'} so far; a result is shown from ${d.needed} finished evenings of a strategy.${paper.whole && d.whole ? '' : ' Warning: a record was changed after it was written.'}`}>
        {Object.keys(paper.money).length > 0 && <div className="mb-4 overflow-x-auto"><table className="w-full"><Head cols={[['Simulated account', true], ['Worth now'], ['S&P 500 fund instead'], ['Cash'], ['Held'], ['Realized'], ['Open gain'], ['Costs and borrowing'], ['Price in doubt'], ['Worst fall'], ['Orders for the next open']]} /><tbody>{Object.entries(paper.money).map(([k, m]) => <tr key={k} className="border-t border-gray-100"><td className={`${tx} min-w-56`}>{m.words}<br /><span className="text-gray-500">{usd(m.begin)} since {day(m.start)}</span></td>{[usd(m.equity), usd(m.spy), usd(m.cash), m.held, usd(m.realized), usd(m.unrealized), usd(Math.abs(m.fees) + Math.abs(m.borrowed)), usd(m.unresolved), signedPct(m.fall, 1), m.orders].map((x, i) => <td key={i} className={td}>{x}</td>)}</tr>)}</tbody></table><p className="mt-1 text-gray-600">The book is only added to. A position whose price cannot be trusted keeps its last trusted value and is never counted as a gain or a loss. Each position starts at 2% of its account.</p></div>}
        {!started ? <p>The first {sides.map((s) => `${paper.plans.filter((x) => x.main && x.side === s).reduce((n, x) => n + x.seen, 0)} ${s === 'buy' ? 'buys' : 'shorts'}`).join(' and ')} are waiting for the open of {day(d.trade_date)}.</p>
          : <table className="w-full"><Head cols={[['Strategy', true], ['Written'], ['Open'], ['Closed'], ['Never filled'], ['No result'], ['Finished evenings'], ['A trade, after costs']]} /><tbody>{got.map((t) => <tr key={t.strategy + (t.older ? '-' : '')} className="border-t border-gray-100"><td className={tx}>{d.kinds[t.kind].name}, {t.side === 'buy' ? 'buys' : 'shorts'}, {t.h} sessions{t.older ? ', earlier rules, counted apart' : ''}</td>{[t.seen, t.open, t.closed, t.expired, t.no_result, t.over].map((x, i) => <td key={i} className={td}>{x}</td>)}<td className={td}>{t.net == null ? '—' : `${signedPct(t.net, 2)}${t.low != null && t.high != null ? ` (${signedPct(t.low, 1)} to ${signedPct(t.high, 1)})` : ''}`}</td></tr>)}</tbody></table>}
        <details className="mt-3"><summary className="cursor-pointer text-indigo-700">Other ways to trade the same opportunities</summary><p className="my-2 text-gray-600">Followed next to the plan in use, without money of their own.</p><table className="w-full"><Head cols={[['Entry', true], ['Stop', true], ['Exit', true], ['Side', true], ['Written'], ['Opened'], ['Open'], ['Closed'], ['Never filled']]} /><tbody>{paper.plans.filter((x) => !x.main).map((x) => <tr key={x.plan.entry + x.plan.stop + x.plan.exit + x.side + (x.older ? '-' : '')} className="border-t border-gray-100"><td className={tx}>{x.plan.entry}</td><td className={tx}>{x.plan.stop}</td><td className={tx}>{x.plan.exit}</td><td className={tx}>{x.side === 'buy' ? 'Buys' : 'Shorts'}{x.older ? ', earlier rules' : ''}</td>{[x.seen, x.opened, x.open, x.closed, x.expired].map((v, i) => <td key={i} className={td}>{v}</td>)}</tr>)}</tbody></table></details>
        {d.caught.length > 0 && <table className="mt-4 w-full"><Head cols={[['Large moves that ended today', true], ['Came'], ['Qualified when it began'], ['Shown on this page'], ['Other side'], ['Missed']]} /><tbody>{d.caught.map((c) => <tr key={c.h + c.side} className="border-t border-gray-100"><td className={tx}>{c.side === 'buy' ? 'Rises' : 'Falls'} over {c.h} sessions</td>{[c.moves, c.named, c.page ?? 'not kept', c.wrong, c.seen].map((x, i) => <td key={i} className={td}>{x}</td>)}</tr>)}</tbody></table>}
        {d.reasons.length > 0 && <table className="mt-4 w-full"><Head cols={[['Why finished leads ended as they did', true], ['Leads'], ['Average, before costs']]} /><tbody>{d.reasons.map((r) => <tr key={r.kind + r.reason} className="border-t border-gray-100"><td className={tx}>{d.kinds[r.kind].name}: {d.reason_words[r.reason].toLowerCase()}</td><td className={td}>{r.n}</td><td className={td}>{signedPct(r.ret, 1)}</td></tr>)}</tbody></table>}
      </Box>
    </div>
  )
}
