import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Forming, type GroupState, type IntelResponse, type Opportunity, type ScoreName, type SetupKind, type Sure, type WaveCategory } from '../lib/api'
import { mktcap, pct, signedPct, usd } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { OpportunityBoard } from './Board'
import { Predicted } from './Predictions'
import { ByStock, ByTrader, LookingBack } from './Register'
import { Badge, Card, Empty, ErrorBanner, Spinner } from './ui'

export const HOLDS: Record<WaveCategory, string> = { micro: '5 sessions', short: '21 sessions', medium: '63 sessions', long: '126 sessions' }
export const KINDS: Record<SetupKind, string> = { before: 'Before the breakout', breakout: 'Breakout', trend: 'Trend continuing', failed: 'Failed breakout', ending: 'Wave ending', resume: 'Wave resuming' }
const WAVE: Record<WaveCategory, string> = { micro: 'Micro wave, 1 to 5 days', short: 'Short-term wave, 5 to 20 days', medium: 'Medium-term wave, 21 to 63 days', long: 'Long-term wave, 63 to 252 days' }
const PERSONA: Record<string, string> = { momentum: 'Momentum trader', swing: 'Swing trader', position: 'Position trader', investor: 'Investor' }
const SCORE: [ScoreName, string, string][] = [['potential', 'Movement potential', 'Place of the day for a move twice its usual size, either way'], ['direction', 'Direction', 'How far its profile leans to this side'],
  ['readiness', 'Entry readiness', 'How close the price is to the entry'], ['alignment', 'Market alignment', 'Market, sector and industry on this side'], ['risk', 'Risk', 'Higher is worse: swings, cost, worst recent day, next report']]
const day = (d: string) => new Date(d.length > 10 ? d : `${d}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
const when = (d: string) => (d.length > 10 ? new Date(d).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : day(d))
export const signed = (x: number) => { const v = Math.round(x * 1000) / 10; return v === 0 ? '0.0' : `${v > 0 ? '+' : ''}${v.toFixed(1)}` }
export const points = (e: Sure | null | undefined) => (e ? signed(e.mean) : '—')
export const range = (e: Sure | null | undefined) => (e ? `${signed(e.low)} to ${signed(e.high)}` : '')
const Cap = (s: string) => s[0].toUpperCase() + s.slice(1)
const Ticker = ({ t }: { t: string }) => <Link to={`/research?ticker=${t}`} className="font-semibold text-gray-900 hover:text-indigo-700">{t}</Link>
const Side = ({ s }: { s: string }) => <Badge tone={s === 'buy' ? 'green' : 'red'}>{s === 'buy' ? 'Buy' : 'Short'}</Badge>
const th = 'px-2 pb-2 text-right font-medium', td = 'tnum whitespace-nowrap px-2 py-1.5 text-right'

function Scores({ r }: { r: Opportunity }) {
  return (
    <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-5">
      {SCORE.map(([k, name, what]) => (
        <div key={k} title={what}>
          <dt className="text-gray-600">{name}</dt>
          <dd className="flex items-center gap-2"><span className="tnum w-7 font-medium text-gray-900">{Math.round(r[k])}</span>
            <span className="h-1.5 flex-1 rounded bg-gray-100" aria-hidden><span className={`block h-1.5 rounded ${k === 'risk' ? 'bg-amber-500' : 'bg-indigo-500'}`} style={{ width: `${r[k]}%` }} /></span></dd>
        </div>
      ))}
    </dl>
  )
}

function Plan({ r }: { r: Opportunity }) {
  const p = r.plan, buy = r.side === 'buy'
  return (
    <div className="mt-3 text-sm text-gray-700">
      <p><b className="font-medium text-gray-900">Entry.</b> {p.trigger === 'break' ? <>{buy ? 'Buy' : 'Sell short'} when the price {buy ? 'rises through' : 'falls through'} {usd(p.entry, 2)}, within {p.valid} sessions; otherwise no trade.</> : <>{buy ? 'Buy' : 'Sell short'} at the next open, near {usd(p.entry, 2)}.</>}{' '}
        <b className="font-medium text-gray-900">Wrong {buy ? 'below' : 'above'}</b> {usd(p.stop, 2)}, {pct(p.risk, 1)} away{p.main === 'time' && ' (this setup was tested without a stop)'}.{' '}
        <b className="font-medium text-gray-900">Exits to consider.</b> {p.targets.map((t) => `${usd(Math.max(t.price, 0), 2)} for ${t.times} times the risk`).join(', ')}, or after {p.hold} sessions. Cost about {pct(p.cost, 2)}.{!buy && p.available && <> <b className="font-medium text-gray-900">Borrowing.</b> {BORROW[p.available]}; we count {pct(p.borrow ?? 0, 0)} a year, {pct(p.borrow_hard ?? 0, 0)} if it turns out hard. Check with your broker first.</>}</p>
      {p.past && <p className="mt-1 text-gray-600">Past trades of this setup: {pct(p.past.win, 0)} made money, {signedPct(p.past.gain, 1)} when right and {signedPct(p.past.loss, 1)} when wrong, {signedPct(p.past.net, 1)} on average after costs ({p.past.trades.toLocaleString()} trades). With an exit at twice the risk, {p.needed != null && pct(p.needed, 0)} must get there to break even.</p>}
    </div>
  )
}

export const BORROW: Record<string, string> = { easy: 'Probably easy', unknown: 'Not known', hard: 'Probably hard' }
const RULES: Record<string, string> = { momentum: 'six-month return', calm: 'calm swings', reversal: 'five-day reversal', liquid: 'dollars traded' }

function Depth({ r }: { r: Opportunity }) {
  const a = r.answers, k = r.alike, buy = r.side === 'buy', hold = a ? String(a.h) : '', s = k?.holds[hold], bad = r.conditions?.filter((c) => c.label === 'negative') ?? [], good = r.conditions?.filter((c) => c.label === 'positive') ?? []
  const row = (q: string, text: string, useful: boolean) => <li key={q} className="py-1"><b className="font-medium text-gray-900">{q}</b> {text}{!useful && <span className="text-gray-600"> Weak evidence: no better than a simple rule.</span>}</li>
  return (
    <details className="mt-3 text-sm text-gray-700"><summary className="cursor-pointer font-medium text-indigo-700 hover:text-indigo-900">Likely size, timing, similar cases and conditions</summary>
      <div className="mt-2 grid gap-4 md:grid-cols-2">
        {a && <div><h4 className="font-medium text-gray-900">What stocks like this did in 2021 to 2026, within {a.h} sessions</h4><ul className="mt-1 divide-y divide-gray-100">
          {row('Large move?', `${pct(a.with, 1)} made ${pct(a.size_needed, 0)} or more ${buy ? 'up' : 'down'}, ${pct(a.against, 1)} the other way; usual is ${pct(a.base_with, 1)} and ${pct(a.base_against, 1)}.`, a.beats.potential)}
          {row('Which way?', `Its profile leans this way more than ${Math.round(a.places.direction)}% of stocks.`, a.beats.direction)}
          {row('How far?', `Half of them went ${a.size[0].toFixed(1)} to ${a.size[2].toFixed(1)} times their usual distance, either way.`, a.beats.magnitude)}
          {row('When?', `Half made their largest move between sessions ${Math.max(1, Math.round(a.when[0] * a.h))} and ${Math.round(a.when[2] * a.h)}.`, a.beats.duration)}
          {row('Wait for a better price?', `${pct(a.better_price, 0)} offered a clearly better one in the first ${Math.ceil(a.h / 5)} ${Math.ceil(a.h / 5) === 1 ? 'session' : 'sessions'}; usual is ${pct(a.better_usual, 0)}.`, a.beats.wait)}
          {row('How far against it?', `Half of them went ${pct(Math.min(Math.abs(a.hurt[0]), Math.abs(a.hurt[2])), 0)} to ${pct(Math.max(Math.abs(a.hurt[0]), Math.abs(a.hurt[2])), 0)} against a ${buy ? 'buyer' : 'short'} on the way.`, a.beats.risk)}</ul></div>}
        <div>
          {k && <><h4 className="font-medium text-gray-900">The {k.cases} most similar cases of 2014 to 2020</h4>
            {s ? <p className="mt-1">After {hold} sessions the middle one was {signedPct(s.range[1], 1)}; eight in ten lay between {signedPct(s.range[0], 0)} and {signedPct(s.range[2], 0)}. {pct(s.rose, 0)} rose. Such ranges were too narrow in our check: they held 7 in 10.</p> : <p className="mt-1">Similar cases are followed for 21 sessions or longer, this trade is shorter. After 21 sessions the middle one was {signedPct(k.holds['21'].range[1], 1)}.</p>}
            <p className="mt-1 text-gray-600">Closest: {k.closest.map((c) => `${c.t.replace('~', '')} ${new Date(`${c.d}T12:00:00`).toLocaleDateString('en-US', { month: 'short', year: 'numeric' })} (${signedPct(hold === '63' ? c.r63 : hold === '126' ? c.r126 : c.r21, 0)})`).join(', ')}</p></>}
          {r.conditions && r.conditions.length > 0 && <><h4 className="mt-3 font-medium text-gray-900">This setup under tonight's conditions</h4>
            <p className="mt-1">{good.length ? `Makes money: ${good.map((c) => `${c.axis.toLowerCase()} ${c.value}`).join(', ')}. ` : ''}{bad.length ? `Lost money in the past with: ${bad.map((c) => `${c.axis.toLowerCase()} ${c.value} (${signedPct(c.net ?? 0, 1)})`).join(', ')}.` : 'None of tonight\u2019s conditions is a proven loser for it.'}{!good.length && ' None is a proven winner.'}</p></>}
          {r.simple && <><h4 className="mt-3 font-medium text-gray-900">Where simple rules would put it, of {r.of}</h4><p className="mt-1">{Object.entries(r.simple).map(([n, v]) => `${RULES[n]}: number ${v}`).join(', ')}. Ours: number {r.place}.</p></>}
        </div>
      </div>
    </details>
  )
}

function Card1({ r }: { r: Opportunity }) {
  return (
    <li className="border-t border-gray-100 py-4 first:border-t-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <div className="flex flex-wrap items-center gap-2"><Side s={r.side} /><Ticker t={r.ticker} /><span className="text-sm text-gray-600">{r.name}</span></div>
        <div className="tnum text-sm text-gray-600">closed at {usd(r.close, 2)}, {mktcap(r.dollars)} a day</div>
      </div>
      <p className="mt-1 text-sm text-gray-700"><b className="font-medium text-gray-900">{KINDS[r.kind]}.</b> {WAVE[r.category]}. {PERSONA[r.persona]}. Number {r.place} of {r.of} with this setup, rank score {Math.round(r.rank)}.{r.stage && ` Its ${r.category} wave is ${r.stage.name}, for ${r.stage.sessions} ${r.stage.sessions === 1 ? 'session' : 'sessions'}.`}</p>
      {r.money && <p className="mt-1 text-sm text-gray-700"><Badge tone={r.money.label === 'positive' ? 'green' : r.money.label === 'negative' ? 'red' : 'gray'}>{r.money.label === 'negative' ? 'Lost money in the past' : r.money.label === 'positive' ? 'Made money in both periods' : 'Not proven to make money'}</Badge> {r.money.net != null && <span className="tnum">{signedPct(r.money.net, 1)} a trade after costs (range {signed(r.money.low!)} to {signed(r.money.high!)}), {r.money.n.toLocaleString()} trades.</span>}{r.money.lead && ` Against the average stock: ${{ ahead: 'ahead in both periods', behind: 'behind', inconclusive: 'not proven', few: 'too few trades' }[r.money.lead]}.`}</p>}
      <Scores r={r} />
      <Plan r={r} />
      <Depth r={r} />
      <div className="mt-3 grid gap-4 text-sm md:grid-cols-2">
        <div><h4 className="font-medium text-gray-900">Speaks for it</h4>{r.for.length ? <ul className="mt-1 list-disc space-y-0.5 pl-5 text-gray-700">{r.for.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="mt-1 text-gray-600">Nothing beyond the setup itself.</p>}</div>
        <div><h4 className="font-medium text-gray-900">Speaks against it</h4>{r.against.length ? <ul className="mt-1 list-disc space-y-0.5 pl-5 text-gray-700">{r.against.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="mt-1 text-gray-600">Nothing found.</p>}</div>
      </div>
      {r.catalysts.length > 0 && <ul className="mt-3 space-y-0.5 text-sm text-gray-700">{r.catalysts.map((c) => (
        <li key={c.kind + c.text}><b className="font-medium text-gray-900">{c.kind}{c.at && `, ${when(c.at)}`}.</b> {c.link ? <a href={c.link} target="_blank" rel="noreferrer" className="text-indigo-700 hover:underline">{c.text}</a> : c.text}{c.source && ` (${c.source})`}</li>))}</ul>}
    </li>
  )
}

function Ranked({ d }: { d: IntelResponse }) {
  const [side, setSide] = useState<'all' | 'buy' | 'short'>('all'), [who, setWho] = useState('all')
  const rows = d.rows.filter((r) => (side === 'all' || r.side === side) && (who === 'all' || r.persona === who)), people = [...new Set(d.rows.map((r) => r.persona))]
  const chip = (on: boolean) => `rounded-lg border px-3 py-1.5 text-sm font-medium transition ${on ? 'border-indigo-500 bg-indigo-50 text-indigo-700' : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300'}`
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        {([['all', 'Both sides'], ['buy', 'Buys'], ['short', 'Shorts']] as const).map(([k, l]) => <button key={k} aria-pressed={side === k} onClick={() => setSide(k)} className={chip(side === k)}>{l} <span className="tnum text-gray-500">{k === 'all' ? d.rows.length : d.rows.filter((r) => r.side === k).length}</span></button>)}
        <span className="w-3" />
        {['all', ...people].map((p) => <button key={p} aria-pressed={who === p} onClick={() => setWho(p)} className={chip(who === p)}>{p === 'all' ? 'Every persona' : PERSONA[p]}</button>)}
      </div>
      <Card className="px-5 py-2">{rows.length ? <ul>{rows.map((r) => <Card1 key={r.ticker + r.category + r.kind + r.side} r={r} />)}</ul> : <Empty message="No opportunity of this kind tonight." />}</Card>
      <Card className="mt-4 p-5 text-sm text-gray-700">
        <h3 className="text-base font-semibold text-gray-900">Left out tonight: {(d.looked - d.rows.length).toLocaleString()} of {d.looked.toLocaleString()}</h3>
        <p className="mt-1">Every one of them is in the journal with its scores, so we can see later whether leaving it out was right.</p>
        <ul className="mt-2 divide-y divide-gray-100">{d.left.map((x) => <li key={x.why} className="flex justify-between gap-4 py-1.5"><span>{x.why}</span><span className="tnum">{x.n.toLocaleString()}</span></li>)}</ul>
      </Card>
    </>
  )
}

function FormingNow({ d }: { d: IntelResponse }) {
  const [cat, setCat] = useState<WaveCategory>('short')
  const table = (side: 'buy' | 'short') => {
    const rows = d.forming.filter((r) => r.category === cat && r.side === side), s = d.study.ignition[cat][side === 'buy' ? 'up' : 'dn']
    return (
      <Card className="p-5">
        <h3 className="text-base font-semibold text-gray-900">{side === 'buy' ? 'Rises forming' : 'Falls forming'}</h3>
        <p className="mt-1 text-sm text-gray-600">Of stocks this close to a level, {pct(s.base_check, 1)} broke out soon and went on to travel twice their usual distance. Of the best tenth by our score, {pct(s.tenths_check[9], 1)} did (2021 to 2026, years the score had not seen).</p>
        <div className="mt-3 overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-xs text-gray-600"><th className="px-2 pb-2 text-left font-medium">Stock</th><th className={th}>Close</th><th className={th}>Level</th><th className={th}>Chance</th><th className={th}>Forming</th><th className={th}>Next report</th></tr></thead>
          <tbody>{rows.map((r: Forming) => <tr key={r.ticker} className="border-t border-gray-100"><td className="px-2 py-1.5"><Ticker t={r.ticker} /> <span className="text-gray-600">{r.industry}</span></td><td className={td}>{usd(r.close, 2)}</td><td className={td}>{usd(r.level, 2)}</td><td className={td}>{pct(r.chance, 1)}</td><td className={td}>{r.days} {r.days === 1 ? 'session' : 'sessions'}</td><td className={td}>{r.report ? day(r.report) : '—'}</td></tr>)}</tbody></table></div>
      </Card>
    )
  }
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2">{(Object.keys(WAVE) as WaveCategory[]).map((k) => <button key={k} aria-pressed={k === cat} onClick={() => setCat(k)} className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition ${k === cat ? 'border-indigo-500 bg-indigo-50 text-indigo-700' : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300'}`}>{WAVE[k]}</button>)}</div>
      <p className="mb-4 max-w-3xl text-sm text-gray-700">Stocks close to a level that show at least two signs of formation: smaller swings, a growing lead over the market, less volume against them. This is a watch list, not a list of trades: the score finds stocks that are more likely to take off, but buying all of the best tenth still did not beat the average stock after costs, because the failures cost as much as the winners made.</p>
      <div className="grid gap-4 xl:grid-cols-2">{table('buy')}{table('short')}</div>
    </>
  )
}

const TONE: Record<string, 'green' | 'red' | 'amber' | 'gray' | 'indigo'> = { strengthening: 'green', emerging: 'indigo', fading: 'amber', weakening: 'red', steady: 'gray', bullish: 'green', bearish: 'red', sideways: 'gray', transitional: 'amber' }

function Groups({ rows, title }: { rows: GroupState[]; title: string }) {
  return (
    <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">{title}</h3>
      <div className="mt-3 overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-xs text-gray-600"><th className="px-2 pb-2 text-left font-medium">Name</th><th className="px-2 pb-2 text-left font-medium">State</th><th className={th} title="Average member against the average stock">Lead, 21 days</th><th className={th}>Lead, 63 days</th><th className={th}>Above 50-day average</th><th className={th}>A month ago</th></tr></thead>
        <tbody>{rows.map((g) => <tr key={g.name} className="border-t border-gray-100"><td className="px-2 py-1.5 text-gray-900">{g.name} <span className="tnum text-gray-500">{g.n}</span></td><td className="px-2 py-1.5"><Badge tone={TONE[g.state]}>{Cap(g.state)}</Badge></td><td className={td}>{signedPct(g.ahead_21, 1)}</td><td className={td}>{signedPct(g.ahead_63, 1)}</td><td className={td}>{pct(g.above, 0)}</td><td className={td}>{pct(g.was, 0)}</td></tr>)}</tbody></table></div></Card>
  )
}

function MarketView({ d }: { d: IntelResponse }) {
  const m = d.market, f = m.figures, o = m.month_ago
  const moved = useMemo(() => d.industries.filter((g) => g.state !== 'steady'), [d])
  const rows: [string, string, string][] = [['S&P 500 against its 200-day average', signedPct(f.m_spy_200, 1), signedPct(o.m_spy_200, 1)], ['S&P 500 over 63 days', signedPct(f.m_spy_63, 1), signedPct(o.m_spy_63, 1)], ['Stocks above their 200-day average', pct(f.m_above200, 0), pct(o.m_above200, 0)],
    ['Stocks above their 50-day average', pct(f.m_above50, 0), pct(o.m_above50, 0)], ['Daily swings of the S&P 500', pct(f.m_vol, 1), pct(o.m_vol, 1)]]
  return (
    <div className="space-y-4">
      <Card className="p-5 text-sm text-gray-700">
        <div className="flex flex-wrap items-center gap-2"><h3 className="text-base font-semibold text-gray-900">Market</h3><Badge tone={TONE[m.state]}>{Cap(m.state)}</Badge><span>since {day(m.since)}, {m.sessions} sessions</span></div>
        <table className="mt-3 w-full max-w-xl"><thead><tr className="text-xs text-gray-600"><th className="pb-2 text-left font-medium">Read from</th><th className={th}>Now</th><th className={th}>A month ago</th></tr></thead><tbody>{rows.map(([a, b, c]) => <tr key={a} className="border-t border-gray-100"><td className="py-1.5">{a}</td><td className={td}>{b}</td><td className={td}>{c}</td></tr>)}</tbody></table>
        {m.past && <p className="mt-3">After {m.past.days} past days in this state the S&amp;P 500 made {signedPct(m.past.mkt_63?.mean ?? 0, 1)} over the next 63 sessions, against {signedPct(m.past.usual.mkt_63, 1)} after any day; the range of that average is {range(m.past.mkt_63)}%.</p>}
      </Card>
      <p className="max-w-3xl text-sm text-gray-700">Strengthening and weakening describe where money has been going. In our test, 2014 to 2026, no state of a sector or industry was followed by a dependable lead or lag in the next one to three months, so it is context for a trade and not a reason for one.</p>
      <Groups rows={d.sectors} title="Sectors" />
      <Groups rows={moved} title="Industries that are changing" />
    </div>
  )
}

function StrategiesView({ d }: { d: IntelResponse }) {
  const s = d.strategies, list = (rows: typeof s.agree) => <ul className="mt-2 divide-y divide-gray-100">{rows.map((r) => <li key={r.ticker} className="py-2"><Ticker t={r.ticker} /> <span className="text-gray-600">{r.name}</span>{r.buy.length > 0 && <p>Buy: {r.buy.join(', ')}</p>}{r.short.length > 0 && <p>Short: {r.short.join(', ')}</p>}</li>)}</ul>
  return (
    <div className="grid gap-4 text-sm text-gray-700 xl:grid-cols-2">
      <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">Several strategies, same side</h3>{s.agree.length ? list(s.agree) : <Empty message="None tonight." />}</Card>
      <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">Strategies that disagree</h3>{s.differ.length ? list(s.differ) : <Empty message="None tonight." />}</Card>
      <Card className="p-5 xl:col-span-2"><h3 className="text-base font-semibold text-gray-900">Strategies that repeat each other</h3><p className="mt-1">Two of these agreeing counts for less: at least a quarter of the smaller one's past signals, by stock and week, were also signals of the other.</p>
        <ul className="mt-2 divide-y divide-gray-100">{s.redundant.map((r) => <li key={r.a.join() + r.b.join()} className="flex justify-between gap-4 py-1.5"><span>{r.a_name ?? `Strategy ${r.a[0]}`} and {r.b_name ?? `strategy ${r.b[0]}`} ({r.a[1] === 'buy' ? 'buys' : 'shorts'})</span><span className="tnum">{pct(r.share, 0)}</span></li>)}</ul></Card>
    </div>
  )
}

function Evidence({ d }: { d: IntelResponse }) {
  const j = d.journal, GR: Record<string, string> = { supported: 'Ahead in both', open: 'Not proven', against: 'Behind in both', few: 'Too few' }
  const rk = d.study.ranking, name: Record<string, string> = { rank: 'All five together', ...Object.fromEntries(SCORE.map(([k, n]) => [k, k === 'risk' ? 'Low risk' : n])) }
  return (
    <div className="space-y-4 text-sm text-gray-700">
      <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">Do the setups pay?</h3>
        <p className="mt-1 max-w-3xl">Points a trade ahead of the average stock over the same days, after costs, entered and left as the plan says. A setup behind in both periods is journaled but not shown. "Wave resuming" was added after seeing the first results; tried once on 2003 to 2013, it was not confirmed.</p>
        <div className="mt-3 overflow-x-auto"><table className="w-full"><thead><tr className="text-xs text-gray-600"><th className="px-2 pb-2 text-left font-medium">Setup</th><th className="px-2 pb-2 text-left font-medium">Held</th><th className="px-2 pb-2 text-left font-medium">Side</th><th className={th}>Trades</th><th className={th}>2014 to 2020</th><th className={th}>2021 to 2026</th><th className={th}>Range, 2021 to 2026</th><th className="px-2 pb-2 text-left font-medium">Verdict</th></tr></thead>
          <tbody>{[...d.study.setups].sort((a, b) => Number(a.grade === 'against') - Number(b.grade === 'against')).map((s) => { const x = s.exits[s.kind === 'resume' ? 'time' : 'stop']; return (
            <tr key={s.category + s.kind + s.side} className="border-t border-gray-100"><td className="px-2 py-1.5">{KINDS[s.kind]}</td><td className="px-2 py-1.5">{HOLDS[s.category]}</td><td className="px-2 py-1.5">{s.side > 0 ? 'Buy' : 'Short'}</td><td className={td}>{x?.all.trades.toLocaleString() ?? '—'}</td><td className={td}>{points(x?.learn.ex)}</td><td className={td}>{points(x?.check.ex)}</td><td className={td}>{range(x?.check.ex)}</td><td className="whitespace-nowrap px-2 py-1.5">{GR[s.grade]}</td></tr>) })}</tbody></table></div></Card>
      <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">Does the ranking help?</h3><p className="mt-1 max-w-3xl">The best fifth of each month by a score against the rest of that month, in points a trade. In 2021 to 2026 no score sorted both buys and shorts beyond luck, so read the rank as an order for looking, not as a promise.</p>
        <div className="mt-3 overflow-x-auto"><table className="w-full"><thead><tr className="text-xs text-gray-600"><th className="px-2 pb-2 text-left font-medium">Score</th>{['Buys, 2014 to 2020', 'Buys, 2021 to 2026', 'Shorts, 2014 to 2020', 'Shorts, 2021 to 2026'].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
          <tbody>{['rank', ...SCORE.map((s) => s[0])].map((k) => <tr key={k} className="border-t border-gray-100"><td className="px-2 py-1.5">{name[k]}</td>{(['buy', 'short'] as const).flatMap((s) => (['learn', 'check'] as const).map((p) => <td key={s + p} className={td}>{points(rk[s][k][p])} <span className="text-gray-500">({range(rk[s][k][p])})</span></td>))}</tr>)}</tbody></table></div></Card>
      <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">The journal so far</h3>
        <p className="mt-1">{j.rows.toLocaleString()} candidates over {j.evenings} {j.evenings === 1 ? 'evening' : 'evenings'}{j.since && ` since ${day(j.since)}`}, written before the next open and never changed. {j.over} trades have run their full time; results appear here from {j.needed}.{j.changed ? ` ${j.changed} first results would differ with today's prices; the first ones are kept.` : ''}{j.whole === false && ' Warning: a line of the evening log was changed after it was written.'}</p>
        {j.status && <div className="mt-3 overflow-x-auto"><table className="w-full max-w-3xl"><thead><tr className="text-xs text-gray-600"><th className="px-2 pb-2 text-left font-medium">What became of them</th><th className={th}>Shown</th><th className={th}>Left out</th></tr></thead><tbody>{j.status.map((x) => <tr key={x.status} className="border-t border-gray-100"><td className="px-2 py-1.5">{STATE[x.status]}</td><td className={td}>{x.shown.toLocaleString()}</td><td className={td}>{x.left.toLocaleString()}</td></tr>)}</tbody></table></div>}
        {j.log && j.log.length > 0 && <div className="mt-4 overflow-x-auto"><h4 className="font-medium text-gray-900">Every evening, also those with nothing to show</h4><table className="mt-2 w-full max-w-3xl"><thead><tr className="text-xs text-gray-600"><th className="px-2 pb-2 text-left font-medium">After the close of</th><th className={th}>Stocks looked at</th><th className={th}>Setups</th><th className={th}>Buys shown</th><th className={th}>Shorts shown</th></tr></thead><tbody>{j.log.map((x) => <tr key={x.as_of} className="border-t border-gray-100"><td className="px-2 py-1.5">{day(x.as_of)}</td><td className={td}>{x.stocks.toLocaleString()}</td><td className={td}>{x.setups.toLocaleString()}</td><td className={td}>{x.buys}</td><td className={td}>{x.shorts}</td></tr>)}</tbody></table></div>}
        {j.order && j.order.length > 0 && <div className="mt-4 overflow-x-auto"><h4 className="font-medium text-gray-900">Which order worked best so far</h4><table className="mt-2 w-full max-w-3xl"><thead><tr className="text-xs text-gray-600"><th className="px-2 pb-2 text-left font-medium">Ordered by</th><th className={th}>Trades</th><th className={th}>Best fifth against the rest</th><th className={th}>Best fifth made</th><th className={th}>Made money</th></tr></thead><tbody>{j.order.map((x) => <tr key={x.by} className="border-t border-gray-100"><td className="px-2 py-1.5">{Cap(x.by === 'rank' ? 'our rank' : x.by)}</td><td className={td}>{x.trades}</td><td className={td}>{signedPct(x.gap, 1)}</td><td className={td}>{signedPct(x.net, 1)}</td><td className={td}>{pct(x.won, 0)}</td></tr>)}</tbody></table></div>}
        {j.over >= j.needed && <div className="mt-3 overflow-x-auto"><table className="w-full max-w-3xl"><thead><tr className="text-xs text-gray-600"><th className="px-2 pb-2 text-left font-medium">Group</th><th className={th}>Trades</th><th className={th}>Average, after costs</th><th className={th}>Against the average stock</th><th className={th}>Made money</th><th className={th}>Deepest fall</th></tr></thead>
          <tbody>{j.groups.flatMap((g) => ([['shown', 'shown'], ['left', 'left out']] as const).map(([k, l]) => { const x = g[k]; return x && <tr key={g.side + k} className="border-t border-gray-100"><td className="px-2 py-1.5">{g.side === 'buy' ? 'Buys' : 'Shorts'}, {l}</td><td className={td}>{x.trades}</td><td className={td}>{signedPct(x.net, 1)}</td><td className={td}>{signedPct(x.ex, 1)}</td><td className={td}>{pct(x.win, 0)}</td><td className={td}>{signedPct(x.fall, 1)}</td></tr> }))}</tbody></table></div>}
      </Card>
    </div>
  )
}

const STATE: Record<string, string> = { pending: 'Waiting for the entry', running: 'Entered, still held', completed: 'Entered and finished', unfilled: 'Never entered: the price did not come', repeat: 'Same setup already held, no second trade', unresolved: 'No result: the price record cannot be trusted' }
const TABS = [['board', 'Board'], ['ranked', 'Setups, ranked'], ['predicted', 'Predicted'], ['forming', 'Forming now'], ['market', 'Market and industries'], ['strategies', 'Strategies together'], ['evidence', 'How well it works'], ['trader', 'By trader'], ['stock', 'By stock'], ['back', 'Looking back']] as const

export function Opportunities() {
  const { data: d, loading, error } = useAsync(() => api.intel(), []), [tab, setTab] = useState<(typeof TABS)[number][0]>('board')
  const tabs = <div className="mb-4 flex flex-wrap gap-2">{TABS.map(([k, l]) => <button key={k} aria-pressed={k === tab} onClick={() => setTab(k)} className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${k === tab ? 'bg-indigo-600 text-white' : 'bg-white text-gray-700 shadow-sm hover:text-gray-900'}`}>{l}</button>)}</div>
  // the board and the predictions have files of their own and do not wait for this one
  if (tab === 'trader' || tab === 'stock' || tab === 'back') return <div>{tabs}{tab === 'trader' ? <ByTrader /> : tab === 'stock' ? <ByStock /> : <LookingBack />}</div>
  if (tab === 'board' || tab === 'predicted') return <div>{tabs}{tab === 'board' ? <OpportunityBoard /> : <Predicted />}</div>
  if (loading || error || !d?.available) return <div>{tabs}{loading ? <Spinner /> : error ? <ErrorBanner message={error} /> : <Empty message="Not built yet. It is made every night after the lead journal." />}</div>
  const buys = d.rows.filter((r) => r.side === 'buy').length
  return (
    <div>
      <Card className="mb-4 p-5 text-sm text-gray-700">
        <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-semibold text-gray-900">{buys} buys and {d.rows.length - buys} shorts to research for {day(d.trade_date)}</h2><Badge tone={TONE[d.market.state]}>{Cap(d.market.state)} market</Badge></div>
        <p className="mt-1 max-w-3xl">From {d.looked.toLocaleString()} setups after the close of {day(d.as_of)}. {d.rows.some((r) => r.grade === 'supported') ? 'Setups that beat the average stock in both test periods come first.' : 'None of these setups has beaten the average stock dependably after costs, so treat them as candidates to research, not as proven trades.'} All of them are followed from here on.</p>
      </Card>
      {tabs}
      {tab === 'ranked' ? <Ranked d={d} /> : tab === 'forming' ? <FormingNow d={d} /> : tab === 'market' ? <MarketView d={d} /> : tab === 'strategies' ? <StrategiesView d={d} /> : <Evidence d={d} />}
    </div>
  )
}
