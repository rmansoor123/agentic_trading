import { useState } from 'react'
import { api, type Est, type Made, type Two } from '../lib/api'
import { pct, signedPct } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { both, Box, Cap, Choose, Head, td, tx } from './Research'
import { Empty, ErrorBanner, Spinner } from './ui'

const HOLD: [number, string][] = [[5, '5'], [10, '10'], [21, '21'], [42, '42'], [63, '63 sessions']]
const SIDE: ['buy' | 'short', string][] = [['buy', 'Buys'], ['short', 'Shorts']]
const ic = (e: Est) => (e ? `${e[0] >= 0 ? '+' : '−'}${Math.abs(e[0] * 100).toFixed(1)}` : '—'), icr = (e: Est) => (e ? `${(e[1] * 100).toFixed(1)} to ${(e[2] * 100).toFixed(1)}` : '')
const Pair = ({ x, f, r }: { x?: Two<Est>; f: (e: Est) => string; r: (e: Est) => string }) => <>{(['early', 'late'] as const).map((p) => <td key={p} className={`${td} ${x ? both(x.early, x.late) : ''}`}>{x ? f(x[p]) : '—'} <span className="font-normal text-gray-500">{x?.[p] ? `(${r(x[p])})` : ''}</span></td>)}</>
const m1 = (e: Est) => (e ? signedPct(e[0], 2) : '—'), mr = (e: Est) => (e ? `${signedPct(e[1], 1)} to ${signedPct(e[2], 1)}` : '')
const OTHER: Record<string, string> = { half: 'Six-month return', high: 'Close to its one-year high', own: '63 days against its industry', equal: '15 factors, plain average', ridge: '15 factors, learned', logit: '15 factors, chance of leading', drift: 'Earnings drift', chance: 'Chance' }
const years = [['2017 to 2020'], ['2021 to 2026']] as [string][]

function Groups({ rows, name }: { rows: Record<string, Two<Made>>; name: (k: string) => string }) {
  return <table className="w-full"><Head cols={[['', true], ['Cases, 2021 to 2026'], ['Against the average stock, 2017 to 2020'], ['2021 to 2026'], ['Made, 2017 to 2020'], ['2021 to 2026']]} /><tbody>{Object.entries(rows).filter(([, v]) => v.early && v.late).map(([k, v]) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{name(k)}</td><td className={td}>{v.late!.n.toLocaleString()}</td><Pair x={{ early: v.early!.ex, late: v.late!.ex }} f={m1} r={mr} /><Pair x={{ early: v.early!.net, late: v.late!.net }} f={m1} r={mr} /></tr>)}</tbody></table>
}

/** What the four engines, their combinations, the categories of the board and the wave states were worth in the past. */
export function EnginesLabPage() {
  const { data: d, loading, error } = useAsync(() => api.labEngines(), []), [h, setH] = useState(21), [side, setSide] = useState<'buy' | 'short'>('buy')
  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={error} />
  if (!d?.available) return <Empty message="The engine study is not built yet." />
  const label = (k: string) => d.engines[k]?.name ?? d.ways[k] ?? OTHER[k] ?? k, skill = d.skill[h], w = d.waves[h].sides[side], held = d.claims.filter((c) => c.holds)
  return (
    <div className="space-y-4">
      <Box title="Twelve ideas written down before the first result" text={`${held.length === 0 ? 'None' : `${held.length} of 12`} held: a range above zero in both periods, and under 5% chance of luck after correcting for all twelve. These years had been looked at before, so only the forward test can confirm an idea.`}>
        <table className="w-full"><Head cols={[['Idea', true], ...years, ['Chance of luck'], ['Held']]} /><tbody>{d.claims.map((c) => { const money = c.n >= 7 && c.n !== 9, f = money ? m1 : c.n === 9 ? (e: Est) => (e ? signedPct(e[0], 2) : '—') : ic; return <tr key={c.n} className="border-t border-gray-100"><td className={tx}>{c.text}</td><Pair x={c} f={f} r={c.n >= 7 ? mr : icr} /><td className={td}>{pct(c.chance, 0)}</td><td className={td}>{c.holds ? 'Yes' : 'No'}</td></tr> })}</tbody></table>
        <p className="mt-2 text-gray-600">Ideas 1 to 6 are rank correlations times 100: 0 is no knowledge, 3 is good for stocks. The others are returns a trade after costs, or for the early-wave list the share of right names.</p></Box>
      <div className="flex flex-wrap gap-4"><Choose label="Holding time" value={h} onChange={setH} options={HOLD} /><Choose label="Side" value={side} onChange={setSide} options={SIDE} /></div>
      <Box title={`Who puts stocks in the right order over ${h} sessions?`} text="Rank correlation times 100, with its 95% range. Green: above zero in both periods. Red: below zero in both.">
        <table className="w-full"><Head cols={[['', true], ...years, [`Best 20 ${side === 'buy' ? 'buys' : 'shorts'} after costs, 2017 to 2020`], ['2021 to 2026']]} /><tbody>{[...Object.keys(d.engines), ...Object.keys(d.ways), ...Object.keys(OTHER)].map((k) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{label(k)}</td><Pair x={skill[k]} f={ic} r={icr} /><Pair x={d.picks[h][k] && { early: d.picks[h][k][side].early.net, late: d.picks[h][k][side].late.net }} f={m1} r={mr} /></tr>)}</tbody></table></Box>
      <div className="grid gap-4 xl:grid-cols-2">
        <Box title="What each part adds" text="Change of the rank correlation times 100 against the plain average of the four."><table className="w-full"><Head cols={[['', true], ...years]} /><tbody>{Object.entries(d.gain[h]).map(([k, x]) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{k.startsWith('without ') ? `Without ${label(k.slice(8)).toLowerCase()}` : k.startsWith('engines') ? 'Engines added to the 15 learned factors, against those factors' : label(k)}</td><Pair x={x} f={ic} r={icr} /></tr>)}</tbody></table></Box>
        <Box title="Who knows that a large move is coming?" text="The same measure for a large move either way. The plain rival is the stock's own daily swings."><table className="w-full"><Head cols={[['', true], ...years]} /><tbody>{Object.entries(d.move[h]).map(([k, x]) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{k === 'swings' ? 'Daily swings alone' : label(k)}</td><Pair x={x} f={ic} r={icr} /></tr>)}</tbody></table></Box>
      </div>
      <Box title="Do engines that agree do better?" text={`${side === 'buy' ? 'Buys' : 'Shorts'} held ${h} sessions, after costs, by how many engines were strong for and against.`}><Groups rows={d.votes[h][side]} name={Cap} /><h4 className="mb-2 mt-5 font-medium text-gray-900">Two at a time</h4><Groups rows={d.pairs[h][side]} name={(k) => k.split(' + ').map(label).join(' and ')} /></Box>
      <Box title="The categories of the board" text="Past research candidates of each category, all holding times. After costs, a trade."><table className="w-full"><Head cols={[['Category', true], ['Sessions'], ['Cases, 2021 to 2026'], ['With the plan, 2017 to 2020'], ['2021 to 2026'], ['Against the average stock, 2017 to 2020'], ['2021 to 2026']]} />
        <tbody>{Object.entries(d.evidence).filter(([k]) => k.split('|')[1] === side).map(([k, v]) => { const [kind, , hh] = k.split('|'), est = (a: 'plan' | 'ex'): Two<Est> => ({ early: v[a].early.low == null ? null : [v[a].early.net!, v[a].early.low!, v[a].early.high!, 0], late: v[a].late.low == null ? null : [v[a].late.net!, v[a].late.low!, v[a].late.high!, 0] }); return <tr key={k} className="border-t border-gray-100"><td className={tx}>{kind === 'any' ? 'All research candidates' : d.kinds[kind].name}</td><td className={td}>{hh}</td><td className={td}>{v.held.late.n.toLocaleString()}</td><Pair x={est('plan')} f={m1} r={mr} /><Pair x={est('ex')} f={m1} r={mr} /></tr> })}</tbody></table></Box>
      <Box title={`The seven states of a ${d.waves[h].type} wave, ${side === 'buy' ? 'upwards' : 'downwards'}`} text={`What followed within ${h} sessions, 2021 to 2026.`}><table className="w-full"><Head cols={[['State', true], ['Cases'], ['Large move this way'], ['Large move the other way'], ['Usual best'], ['Usual worst'], ['Target before stop'], ['Against the average stock, 2017 to 2020'], ['2021 to 2026']]} />
        <tbody>{Object.entries(w.states).map(([k, v]) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{Cap(k)}</td><td className={td}>{v.late.n.toLocaleString()}</td><td className={td}>{pct(v.late.large_with, 1)}</td><td className={td}>{pct(v.late.large_against, 1)}</td><td className={td}>{signedPct(v.late.best, 1)}</td><td className={td}>{signedPct(v.late.worst, 1)}</td><td className={td}>{pct(v.late.plan_target, 0)}</td><Pair x={{ early: v.early.ex, late: v.late.ex }} f={m1} r={mr} /></tr>)}</tbody></table></Box>
      <Box title="Early-wave lists of 20" text="Right: made the large move on this side. Target first: reached the plan's target before its stop."><table className="w-full"><Head cols={[['List', true], ['Right, 2017 to 2020'], ['2021 to 2026'], ['Wrong way'], ['Target first'], ['Stopped'], ['Made with the plan, 2017 to 2020'], ['2021 to 2026']]} />
        <tbody>{Object.entries(w.lists).map(([k, x]) => { const a = x['20']; return <tr key={k} className="border-t border-gray-100"><td className={tx}>{Cap(k)}</td><td className={td}>{pct(a.early.right, 1)}</td><td className={td}>{pct(a.late.right, 1)}</td><td className={td}>{pct(a.late.wrong_way, 1)}</td><td className={td}>{pct(a.late.target_first, 0)}</td><td className={td}>{pct(a.late.stopped, 0)}</td><Pair x={{ early: a.early.plan, late: a.late.plan }} f={m1} r={mr} /></tr> })}</tbody></table></Box>
      <Box title="Engines for later" text="Planned with the same interface as the four above. None runs yet."><table className="w-full"><Head cols={[['Engine', true], ['Asks', true], ['What is missing', true]]} /><tbody>{d.backlog.map((b) => <tr key={b.name} className="border-t border-gray-100 align-top"><td className={tx}>{b.name}</td><td className={tx}>{b.asks}</td><td className={tx}>{b.missing}</td></tr>)}</tbody></table></Box>
    </div>
  )
}

