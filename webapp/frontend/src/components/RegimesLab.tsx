import { useState } from 'react'
import { api, type PastCell } from '../lib/api'
import { pct, signedPct } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { both, Box, Cap, Choose, Head, td, tx } from './Research'
import { Empty, ErrorBanner, Spinner } from './ui'

const NAME: Record<string, string> = { momentum: 'Momentum', pullback: 'Pullback in a trend', breakout: 'Breakout', squeeze: 'Compression to expansion', emerging: 'Emerging wave', leader: 'Sector leader', catalyst: 'Catalyst', reversal: 'Potential reversal', trend: 'Trend continuing', turn: 'Strength turning' }
const P = ['early', 'late'] as const
const title = (k: string) => { const [a, , h] = k.split('|'); return `${NAME[a] ?? Cap(a)}, ${h}` }
const s1 = (x: number | null | undefined) => (x == null ? '—' : signedPct(x, 1))
const Cell = ({ c }: { c?: PastCell }) => <td className={`${td} ${!c || c[1] == null || c[0] < 200 ? 'text-gray-400' : c[1] > 0 ? 'text-emerald-700' : 'text-red-700'}`}>{c && c[0] ? <>{signedPct(c[1] ?? 0, 2)} <span className="text-gray-500">{c[0].toLocaleString()}</span></> : '—'}</td>

/** Phase 8: do market, group and stock conditions tell which strategy to use, and can a wave be told from a false one? */
export function RegimesLab() {
  const { data: d, loading, error } = useAsync(() => api.labRegimes(), [])
  const [side, setSide] = useState<'buy' | 'short'>('buy'), [key, setKey] = useState('momentum|buy|63'), [what, setWhat] = useState<'market' | 'group' | 'form'>('market'), [h, setH] = useState('42')
  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={error} />
  if (!d?.available) return <Empty message="The regime study is not built yet." />
  const ideas = Object.values(d.verdicts).sort((a, b) => a.n - b.n), keys = Object.keys(d.cells).filter((k) => k.includes(`|${side}|`)), k = keys.includes(key) ? key : keys[0], w = d.waves[h], held = ideas.filter((x) => x.held).length
  const tries = Object.values(d.controls.nothing).reduce((a, x) => a + x.tries, 0), luck = Object.values(d.controls.nothing).reduce((a, x) => a + x.held, 0)
  return (
    <div className="space-y-4">
      <Box title="Can conditions choose the strategy?" text={`${held || 'None'} of ${ideas.length} ideas written down before the results held in both periods after correcting for all of them. So no condition changes the order of the board.`}>
        <ul className="list-disc space-y-1 pl-5">
          <li>Waiting for the right market or group mostly left money idle. Momentum bought only in a bullish market made less a year in both periods.</li>
          <li>The learned wave list was right somewhat more often than a plain list of stocks likely to move, not dependably at 42 sessions, and it did not make more money.</li>
          <li>Stocks just turning from weak to strong did worse afterwards than similar stocks.</li>
          <li>The test itself works: gains and losses planted on purpose were all found, and {luck} of {tries} shuffled conditions passed.</li>
        </ul></Box>

      <Box title="The ideas" text="Difference a trade makes after costs, with its rough 95% range. An idea holds when the range is above zero in both periods.">
        <div className="overflow-x-auto"><table className="w-full"><Head cols={[['Idea', true], ['2017 to 2020'], ['2021 to 2026'], ['Made, 2021 to 2026'], ['Held']]} /><tbody>{ideas.flatMap((x) => x.parts.map((p, i) => <tr key={`${x.n}-${i}`} className="border-t border-gray-100"><td className={tx}>{i === 0 ? `${x.n}. ${x.words}` : ''}{x.parts.length > 1 && <span className="text-gray-500"> {p.h} sessions</span>}</td>
          {P.map((q) => <td key={q} className={`${td} ${both(p.early, p.late)}`}>{p[q] ? <>{signedPct(p[q]![0], 2)} <span className="font-normal text-gray-500">({s1(p[q]![1])} to {s1(p[q]![2])})</span></> : 'too few'}</td>)}<td className={td}>{x.n === 11 || x.n === 13 || x.n === 14 ? '' : p.made.late == null ? '—' : signedPct(p.made.late, 2)}</td><td className={td}>{x.held ? 'Yes' : 'No'}</td></tr>))}</tbody></table></div>
        <p className="mt-3 text-gray-600">Idea 11 is a share of waves, not money. Ideas 13 and 14 are averages a day.</p></Box>

      <Box title="Each strategy under each condition" text="Average trade after costs and the number of cases. Grey: fewer than 200. This shows many averages at once, so single good ones prove nothing.">
        <div className="space-y-3"><Choose label="Side" value={side} onChange={setSide} options={[['buy', 'Buys'], ['short', 'Shorts']]} /><Choose label="Strategy and sessions" value={k} onChange={setKey} options={keys.map((x) => [x, title(x)] as [string, string])} /><Choose label="By" value={what} onChange={setWhat} options={[['market', 'Market'], ['group', 'Group'], ['form', 'Form of the stock']]} /></div>
        <table className="mt-3 w-full"><Head cols={[['Condition', true], ['2017 to 2020'], ['2021 to 2026']]} /><tbody><tr className="bg-gray-50"><td className={tx}>Always</td>{P.map((p) => <Cell key={p} c={d.all[k]?.[p]} />)}</tr>{Object.entries(d.cells[k]).filter(([n]) => n.startsWith(`${what}|`)).map(([n, c]) => <tr key={n} className="border-t border-gray-100"><td className={tx}>{Cap(n.split('|')[1])}</td>{P.map((p) => <Cell key={p} c={c[p]} />)}</tr>)}</tbody></table></Box>

      <Box title="Momentum accounts" text="$200,000 in up to 50 names for 63 sessions each, after costs.">
        <div className="overflow-x-auto"><table className="w-full"><Head cols={[['Way', true], ['A year, 2017 to 2020'], ['Worst fall'], ['A year, 2021 to 2026'], ['Worst fall'], ['S&P 500 fund at the same size']]} /><tbody>{Object.entries(d.momentum).map(([n, x]) => <tr key={n} className="border-t border-gray-100"><td className={tx}>{Cap(n)}</td><td className={td}>{s1(x.early.a_year)}</td><td className={td}>{s1(x.early.fall)}</td><td className={td}>{s1(x.late.a_year)}</td><td className={td}>{s1(x.late.fall)}</td><td className={td}>{s1(x.early.same_exposure)}, {s1(x.late.same_exposure)}</td></tr>)}</tbody></table></div></Box>

      <Box title="Telling a wave from a false one" text="A wave is right when the price goes one usual move up before three quarters of one down.">
        <Choose label="Holding time" value={h} onChange={setH} options={['5', '10', '21', '42', '63'].map((x) => [x, `${x} sessions`] as [string, string])} />
        <div className="overflow-x-auto"><table className="mt-3 w-full"><Head cols={[['List, 2021 to 2026', true], ['Right'], ['All formations'], ['Share of waves it holds'], ['Still to come, moves'], ['A trade, after costs'], ['Against the average stock']]} /><tbody>{Object.entries(w.lists).map(([n, x]) => <tr key={n} className="border-t border-gray-100"><td className={tx}>{Cap(n)}</td><td className={td}>{pct(x.late.right, 0)}</td><td className={td}>{pct(x.late.usual, 0)}</td><td className={td}>{pct(x.late.recall, 0)}</td><td className={td}>{x.late.left.toFixed(2)}</td><td className={td}>{signedPct(x.late.net, 2)}</td><td className={td}>{signedPct(x.late.ex, 2)}</td></tr>)}</tbody></table></div>
        <p className="mt-3">Of {w.missed.late.waves.toLocaleString()} large rises since 2021, {pct(w.missed.late.seen_before, 0)} had a formation before or when they began, {pct(w.missed.late.seen_later, 0)} later, usually after {w.missed.late.delay} sessions, and {pct(w.missed.late.never, 0)} never.</p></Box>

      <Box title="First signs of a turn" text="Buying at the first sign for 42 sessions, against similar stocks of the same day.">
        <div className="overflow-x-auto"><table className="w-full"><Head cols={[['Turn', true], ['Cases since 2021'], ['Confirmed later'], ['Usual wait, sessions'], ['2017 to 2020'], ['2021 to 2026']]} /><tbody>{Object.entries(d.turns).map(([n, x]) => <tr key={n} className="border-t border-gray-100" title={x.was}><td className={tx}>{x.name}</td><td className={td}>{x.late.cases.toLocaleString()}</td><td className={td}>{pct(x.late.confirmed, 0)}</td><td className={td}>{x.late.lead}</td>{P.map((p) => <td key={p} className={`${td} ${both(x.early.matched, x.late.matched)}`}>{x[p].matched ? signedPct(x[p].matched![0], 2) : '—'}</td>)}</tr>)}</tbody></table></div></Box>

      <Box title="States of the market" text={`${d.market.state.episodes} changes since 2017. Averages of the S&P 500 fund in the sessions after; most states are rare, so these are not forecasts.`}>
        <table className="w-full"><Head cols={[['State', true], ['Sessions'], ['Usual length'], ['Next 21, 2017 to 2020'], ['Next 21, 2021 to 2026']]} /><tbody>{Object.entries(d.market.state.states).map(([n, x]) => <tr key={n} className="border-t border-gray-100"><td className={tx}>{Cap(n)}</td><td className={td}>{x.sessions}</td><td className={td}>{x.length}</td>{P.map((p) => <td key={p} className={`${td} ${x['21'][p][2] < 50 ? 'text-gray-400' : ''}`}>{s1(x['21'][p][0])}</td>)}</tr>)}</tbody></table></Box>
    </div>
  )
}
