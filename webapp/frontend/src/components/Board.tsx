import { Fragment, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type BoardResponse, type LeadRow } from '../lib/api'
import { mktcap, pct, signedPct, usd } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { Box, Cap, Choose, Head, td, tx } from './Research'
import { Badge, Card, Empty, ErrorBanner, Spinner } from './ui'

const TONE: Record<string, 'green' | 'red' | 'amber' | 'gray' | 'indigo'> = { validated: 'green', paper: 'indigo', research: 'amber', observation: 'gray', invalidated: 'red' }
const MEANS: Record<string, string> = {
  observation: 'It fits a category, but fewer than two engines support it or one speaks against it.',
  research: 'Two or more engines support it and none speaks against it. Past cases like it have not paid in both test periods, or the entry is not good now.',
  paper: 'Also, past cases like it made money after costs on average in both test periods, with this plan or simply held to the end. All of them are buys, and since 2021 all did worse than the average stock. So follow it on paper, not with money.',
  validated: 'Also, the past gain is beyond luck and 20 finished evenings of its forward test made money. Nothing has reached this yet.',
  invalidated: 'Its stop was touched or its wave failed.',
}
const PERSONAS: [string, string][] = [['all', 'All'], ['swing', 'Swing, 5 to 10 sessions'], ['momentum', 'Momentum, 21 to 42'], ['position', 'Position, 63']]
const day = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
const n0 = (x: number) => Math.round(x)

function Evidence({ d, r }: { d: BoardResponse; r: LeadRow }) {
  const e = d.evidence[`${r.kind}|${r.side}|${r.h}`]
  if (!e) return <p className="text-gray-600">No past cases were measured.</p>
  const line = (name: string, k: 'plan' | 'held' | 'ex') => (
    <tr className="border-t border-gray-100"><td className={tx}>{name}</td>{(['early', 'late'] as const).map((p) => { const x = e[k][p]; return <td key={p} className={td}>{x.net == null ? '—' : signedPct(x.net, 2)} <span className="text-gray-500">{x.low == null ? '' : `(${signedPct(x.low, 1)} to ${signedPct(x.high!, 1)})`}</span></td> })}</tr>
  )
  return (
    <div className="overflow-x-auto"><table className="w-full">
      <Head cols={[['After costs, a trade', true], ['2017 to 2020'], ['2021 to 2026']]} />
      <tbody>{line('With this plan', 'plan')}{line(`Held ${r.h} sessions, no stop`, 'held')}{line('Against the average stock', 'ex')}
        <tr className="border-t border-gray-100"><td className={tx}>Cases</td><td className={td}>{e.held.early.n.toLocaleString()}</td><td className={td}>{e.held.late.n.toLocaleString()}</td></tr>
        <tr className="border-t border-gray-100"><td className={tx}>Made money with the plan</td>{(['early', 'late'] as const).map((p) => <td key={p} className={td}>{e.more[p] ? pct(e.more[p]!.won, 0) : '—'}</td>)}</tr>
        <tr className="border-t border-gray-100"><td className={tx}>Reached target, stopped</td>{(['early', 'late'] as const).map((p) => <td key={p} className={td}>{e.more[p] ? `${pct(e.more[p]!.target, 0)}, ${pct(e.more[p]!.stop, 0)}` : '—'}</td>)}</tr>
      </tbody></table></div>
  )
}

function Detail({ d, r }: { d: BoardResponse; r: LeadRow }) {
  const p = r.plan, buy = r.side === 'buy', li = (xs: string[], empty: string) => (xs.length ? <ul className="mt-1 list-disc space-y-1 pl-5">{xs.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="mt-1">{empty}</p>)
  const H = ({ children }: { children: string }) => <h4 className="font-semibold text-gray-900">{children}</h4>
  return (
    <div className="grid gap-x-8 gap-y-5 bg-gray-50 p-5 text-sm text-gray-700 lg:grid-cols-2">
      <div><H>Why now</H><p className="mt-1">{d.kinds[r.kind].why}.</p>{li(r.for, 'Nothing beyond the category itself.')}</div>
      <div><H>What speaks against it</H>{li(r.against, 'Nothing on this board.')}{r.why_not.length > 0 && <p className="mt-2">{r.class === 'paper' ? 'Not validated' : 'Not a higher class'}: {r.why_not.join('; ')}.</p>}</div>
      <div><H>Plan</H>
        <dl className="tnum mt-1 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt>Entry</dt><dd>Next open, if it is between {usd(p.zone[0], 2)} and {usd(p.zone[1], 2)}</dd>
          <dt>Wrong if</dt><dd>It touches {usd(p.stop, 2)} ({signedPct(buy ? -p.risk : p.risk, 1)})</dd>
          <dt>Target</dt><dd>{usd(p.target, 2)} ({signedPct(buy ? p.gain : -p.gain, 1)}), 1.5 usual moves for {r.h} sessions</dd>
          <dt>Else</dt><dd>Out after {r.h} sessions</dd>
          <dt>Gain to risk</dt><dd>{p.ratio?.toFixed(1)} to 1 after costs of {pct(p.cost, 2)}; it must reach the target in {pct(p.needed ?? 0, 0)} of cases to break even</dd>
          <dt>Trades a day</dt><dd>{mktcap(r.dollars)}</dd>
          {!buy && <><dt>Borrowing</dt><dd>{Cap(p.available ?? 'not known')}; ask your broker</dd></>}
        </dl></div>
      <div><H>{`Past cases: ${d.kinds[r.kind].name.toLowerCase()}, ${buy ? 'buys' : 'shorts'}`}</H><div className="mt-1"><Evidence d={d} r={r} /></div></div>
      <div><H>The four engines</H>
        <table className="mt-1 w-full"><Head cols={[['Engine', true], ['For this side, of 100'], ['Five sessions ago'], ['Facts known']]} /><tbody>{Object.entries(r.engines).map(([k, e]) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{d.engines[k].name}</td><td className={`${td} ${e.place >= 80 ? 'font-medium text-emerald-700' : e.place <= 20 ? 'text-red-700' : ''}`}>{n0(e.place)}</td><td className={td}>{n0(e.place - e.gain)}</td><td className={td}>{pct(e.cover, 0)}</td></tr>)}</tbody></table>
        <p className="mt-2">Chance of a large move, either way: higher than {n0(r.large)}% of stocks. {Cap(r.wave.type)} wave: {r.wave.state}{r.wave.state !== 'no wave' ? ` for ${r.wave.sessions} ${r.wave.sessions === 1 ? 'session' : 'sessions'}` : ''}.</p></div>
      <div><H>Catalysts and context</H>
        <ul className="mt-1 space-y-1">{r.catalysts.map((c, i) => <li key={i}><span className="text-gray-500">{c.kind}, {day(c.at)}:</span> {c.link ? <a href={c.link} target="_blank" rel="noreferrer" className="text-indigo-700 hover:underline">{c.text}</a> : c.text}</li>)}{!r.catalysts.length && <li>No dated catalyst found.</li>}</ul>
        <p className="mt-2">{r.industry}{r.group ? `, ${r.group}` : ''}. Market {d.market.state}.{r.also.length > 0 && ` Also fits: ${r.also.map((k) => d.kinds[k].name.toLowerCase()).join(', ')}.`}</p>
        {r.alike && <p className="mt-2">After the {r.alike.cases} most similar moments of 2014 to 2020, the middle stock made {signedPct(r.alike.range[1], 1)} in {r.alike.h} sessions; one in ten made less than {signedPct(r.alike.range[0], 1)}, one in ten more than {signedPct(r.alike.range[2], 1)}.</p>}
        <p className="mt-2">Forward test of this category: {r.forward ? `${r.forward.evenings} ${r.forward.evenings === 1 ? 'evening' : 'evenings'} written, ${r.forward.over} finished${r.forward.net != null ? `, ${signedPct(r.forward.net, 2)} a trade` : `; results from ${d.needed}`}` : 'starts tonight'}.</p></div>
    </div>
  )
}

function Table({ d, rows, more }: { d: BoardResponse; rows: LeadRow[]; more?: Record<string, number> }) {
  const [open, setOpen] = useState<string | null>(null)
  return (
    <div className="overflow-x-auto"><table className="w-full text-sm"><Head cols={[['Stock', true], ['Opportunity', true], ['Evidence', true], ['Engines for'], ['Sessions'], ['Close'], ['Wrong at'], ['Target'], ['Past cases since 2021, with the plan'], ['Held to the end'], ['']]} />
      <tbody>{rows.map((r) => { const k = `${r.ticker}|${r.side}|${r.kind}|${r.h}`, e = d.evidence[`${r.kind}|${r.side}|${r.h}`]; return (
        <Fragment key={k}><tr className="border-t border-gray-100">
          <td className={tx}><Link to={`/ticker/${r.ticker}`} className="font-semibold text-indigo-700 hover:underline">{r.ticker}</Link> <span className="text-gray-600">{(r.name ?? '').replace(/ - .*$/, '').slice(0, 26)}</span></td>
          <td className={tx}>{d.kinds[r.kind].name}{more?.[`${r.ticker}|${r.side}`] ? <span className="text-gray-500"> and {more[`${r.ticker}|${r.side}`]} more</span> : null}</td><td className={tx}><span className="whitespace-nowrap"><Badge tone={TONE[r.class]}>{d.classes[r.class].replace(' candidate', '')}</Badge></span></td>
          <td className={td}>{Object.values(r.engines).filter((x) => x.place >= 80).length} of 4</td><td className={td}>{r.h}</td><td className={td}>{usd(r.close, 2)}</td><td className={td}>{usd(r.plan.stop, 2)}</td><td className={td}>{usd(r.plan.target, 2)}</td>
          <td className={td}>{e?.plan.late.net == null ? '—' : signedPct(e.plan.late.net, 2)}</td><td className={td}>{e?.held.late.net == null ? '—' : signedPct(e.held.late.net, 2)}</td>
          <td className={td}><button className="text-indigo-700 hover:underline" aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)}>{open === k ? 'Close' : 'Details'}</button></td></tr>
          {open === k && <tr><td colSpan={11} className="p-0"><Detail d={d} r={r} /></td></tr>}</Fragment>) })}</tbody></table></div>
  )
}

/** The opportunity board: what to look at for the next open, why, and how strong the evidence is. */
export function OpportunityBoard() {
  const { data: d, loading, error } = useAsync(() => api.board(), []), [who, setWho] = useState('all'), [kind, setKind] = useState('all')
  const rows = useMemo(() => (d?.available ? d.rows.filter((r) => r.kind !== 'watch' && (who === 'all' || r.persona === who) && (kind === 'all' || r.kind === kind)) : []), [d, who, kind])
  // every kind at once: one line a stock, its best class first; the other kinds it fits are one click away
  const [shown, more] = useMemo(() => {
    if (kind !== 'all') return [rows, {} as Record<string, number>]
    const order = ['validated', 'paper', 'research', 'observation', 'invalidated'], best = new Map<string, LeadRow>(), n: Record<string, number> = {}
    const power = (r: LeadRow) => Object.values(r.engines).filter((e) => e.place >= 80).length * 1000 + Object.values(r.engines).reduce((a, e) => a + e.place, 0)
    rows.forEach((r) => { const k = `${r.ticker}|${r.side}`, b = best.get(k); if (b) n[k] = (n[k] ?? 0) + 1; if (!b || order.indexOf(r.class) < order.indexOf(b.class)) best.set(k, r) })
    return [[...best.values()].sort((a, b) => order.indexOf(a.class) - order.indexOf(b.class) || power(b) - power(a)), n]
  }, [rows, kind])
  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={error} />
  if (!d?.available) return <Empty message="Not built yet. It is made every night after the predictions." />
  const main = d.rows.filter((r) => r.kind !== 'watch'), n = (s: string, c?: string) => new Set(main.filter((r) => r.side === s && (!c || r.class === c)).map((r) => r.ticker)).size, watch = d.rows.filter((r) => r.kind === 'watch')
  const live = d.track.filter((t) => t.running + t.target + t.stop + t.time + t.no_fill > 0)
  return (
    <div className="space-y-4">
      <Card className="p-5 text-sm text-gray-700">
        <h3 className="text-base font-semibold text-gray-900">{n('buy')} buys and {n('short')} shorts for {day(d.trade_date)}</h3>
        <p className="mt-1 max-w-3xl">{n('buy', 'paper') + n('short', 'paper')} are paper-trading candidates, {n('buy', 'validated') + n('short', 'validated') || 'none'} {n('buy', 'validated') + n('short', 'validated') === 1 ? 'is' : 'are'} validated. They come from {d.stocks.toLocaleString()} stocks after the close of {day(d.as_of)}, strongest engine support first. That order is a place among tonight's stocks, not a chance of winning.</p>
        <div className="mt-3 flex flex-wrap gap-4"><Choose label="Trader" value={who} onChange={setWho} options={PERSONAS} /></div>
        <div className="mt-3"><Choose label="Kind" value={kind} onChange={setKind} options={[['all', 'All'], ...Object.entries(d.kinds).filter(([k]) => k !== 'watch' && main.some((r) => r.kind === k)).map(([k, v]) => [k, v.name] as [string, string])]} /></div>
      </Card>
      {(['buy', 'short'] as const).map((s) => { const q = shown.filter((r) => r.side === s); return (
        <Card key={s} className="p-5"><h3 className="mb-2 text-base font-semibold text-gray-900">{s === 'buy' ? 'Buys' : 'Shorts'} <span className="tnum font-normal text-gray-500">{q.length}</span></h3>
          {q.length ? <Table d={d} rows={q} more={more} /> : <p className="text-sm text-gray-600">Nothing fits tonight.</p>}</Card>) })}
      <Box title="What the labels mean"><dl className="space-y-2">{Object.entries(d.classes).map(([k, v]) => <div key={k} className="sm:flex sm:gap-3"><dt className="w-48 shrink-0"><Badge tone={TONE[k]}>{v}</Badge></dt><dd>{MEANS[k]}</dd></div>)}</dl></Box>
      {watch.length > 0 && <Box title="Watchlist" text="A wave of up to 63 sessions may be forming. Nothing has happened yet, so there is no trade."><p>{(['buy', 'short'] as const).map((s) => <span key={s} className="mr-6">{s === 'buy' ? 'Upwards' : 'Downwards'}: {watch.filter((r) => r.side === s).map((r, i) => <Fragment key={r.ticker}>{i > 0 && ', '}<Link to={`/ticker/${r.ticker}`} className="text-indigo-700 hover:underline">{r.ticker}</Link></Fragment>)}</span>)}</p></Box>}
      {d.gone.length > 0 && <Box title="Earlier leads that turned out wrong"><table className="w-full"><Head cols={[['Stock', true], ['Written', true], ['Opportunity', true], ['What happened', true], ['Made']]} /><tbody>{d.gone.map((r) => <tr key={r.as_of + r.ticker + r.kind + r.h} className="border-t border-gray-100"><td className={tx}>{r.ticker}, {r.side}</td><td className={tx}>{day(r.as_of)}</td><td className={tx}>{d.kinds[r.kind].name}, {r.h} sessions</td><td className={tx}>{r.status === 'stop' ? 'Stop touched' : Cap(r.status)}</td><td className={td}>{r.ret == null ? '—' : signedPct(r.ret, 1)}</td></tr>)}</tbody></table></Box>}
      <Box title="Forward test" text={`Every lead above and its plan is written down before the next open and never changed. ${d.evenings} ${d.evenings === 1 ? 'evening' : 'evenings'} so far${d.since ? `, since ${day(d.since)}` : ''}; a result is shown from ${d.needed} finished evenings.${d.whole ? '' : ' Warning: a line of the evening log was changed after it was written.'}`}>
        {live.length > 0 && <table className="w-full"><Head cols={[['Leads', true], ['Written'], ['Waiting'], ['Running'], ['Target'], ['Stopped'], ['Time over'], ['Not filled']]} /><tbody>{live.map((t) => <tr key={t.class + t.side} className="border-t border-gray-100"><td className={tx}>{d.classes[t.class]}, {t.side === 'buy' ? 'buys' : 'shorts'}</td>{[t.leads, t.waiting, t.running, t.target, t.stop, t.time, t.no_fill].map((x, i) => <td key={i} className={td}>{x}</td>)}</tr>)}</tbody></table>}
        {d.caught.length > 0 && <table className="mt-4 w-full"><Head cols={[['Large moves that ended today', true], ['Came'], ['Were on the board'], ['Other side'], ['Missed']]} /><tbody>{d.caught.map((c) => <tr key={c.h + c.side} className="border-t border-gray-100"><td className={tx}>{c.side === 'buy' ? 'Rises' : 'Falls'} over {c.h} sessions</td>{[c.moves, c.named, c.wrong, c.seen].map((x, i) => <td key={i} className={td}>{x}</td>)}</tr>)}</tbody></table>}
        {d.reasons.length > 0 && <table className="mt-4 w-full"><Head cols={[['Why finished leads ended as they did', true], ['Leads'], ['Average, before costs']]} /><tbody>{d.reasons.map((r) => <tr key={r.kind + r.reason} className="border-t border-gray-100"><td className={tx}>{d.kinds[r.kind].name}: {d.reason_words[r.reason].toLowerCase()}</td><td className={td}>{r.n}</td><td className={td}>{signedPct(r.ret, 1)}</td></tr>)}</tbody></table>}
      </Box>
    </div>
  )
}
