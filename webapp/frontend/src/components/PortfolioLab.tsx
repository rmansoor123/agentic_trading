import { useState } from 'react'
import { api, type StudyAccount } from '../lib/api'
import { pct, signedPct } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { both, Box, Cap, Choose, Head, td, tx } from './Research'
import { Empty, ErrorBanner, Spinner } from './ui'

const P = ['early', 'late'] as const, YEARS = { early: '2017 to 2020', late: '2021 to 2026' }
const PART: Record<string, string> = { market: 'Market', sector: 'Sectors', choice: 'Which stocks', size: 'Sizes', short: 'Stocks sold short', hedge: 'S&P 500 hedge', trading: 'Prices paid', costs: 'Costs', borrowing: 'Borrowing' }
const UNIT: Record<string, (x: number) => string> = { '4': (x) => x.toFixed(3), '5': (x) => x.toFixed(3), '6': (x) => x.toFixed(3) }
const COLS: [string, (x: StudyAccount) => string][] = [['A year', (x) => signedPct(x.a_year, 1)], ['Swing', (x) => pct(x.swing, 0)], ['Sharpe', (x) => x.sharpe.toFixed(2)], ['Worst fall', (x) => signedPct(x.fall, 0)], ['Times the market', (x) => x.beta.toFixed(2)], ['Invested', (x) => pct(x.exposure, 0)], ['S&P 500 at that size', (x) => signedPct(x.same_exposure, 1)], ['Turnover a year', (x) => `${x.turnover.toFixed(1)}x`], ['Longest time below its high', (x) => `${x.longest_under} sessions`]]

/** Phase 9: how a portfolio is built, hedged and sized, and what wave facts add. */
export function PortfolioLab() {
  const { data: d, loading, error } = useAsync(() => api.labPortfolio(), []), [p, setP] = useState<'early' | 'late'>('late')
  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={error} />
  if (!d?.available) return <Empty message="The portfolio study is not built yet." />
  const ideas = Object.entries(d.verdicts).sort((a, b) => +a[0] - +b[0]), held = ideas.filter(([, x]) => x.held), spy = d.spy[p], rnd = d.random[p]
  const table = (xs: [string, StudyAccount][]) => <table className="w-full"><Head cols={[['Account', true], ...COLS.map(([c]) => [c] as [string])]} /><tbody>{xs.map(([n, x]) => <tr key={n} className="border-t border-gray-100"><td className={tx}>{Cap(n)}</td>{COLS.map(([c, f]) => <td key={c} className={td}>{f(x)}</td>)}</tr>)}
  </tbody></table>
  const period = <Choose label="Period" value={p} onChange={setP} options={P.map((x) => [x, YEARS[x]] as ['early' | 'late', string])} />
  return (
    <div className="space-y-4">
      <Box title="Can a better built portfolio earn more?" text={`${held.length} of ${ideas.length} ideas written down before the results held in both periods. None of them made more money.`}>
        <ul className="list-disc space-y-1 pl-5">
          <li>Cutting momentum back while its own swings were high made it worse, not better. The same smaller size held all the time did better.</li>
          <li>Limits on sectors and market exposure made falls smaller. Much of that is simply holding more cash.</li>
          <li>Momentum beat all 20 accounts of comparable stocks drawn at random in both periods, but the lead is not beyond luck. Since 2021 the S&amp;P 500 paid better for its swings.</li>
          <li>Wave facts forecast how far a momentum stock will move somewhat better. Used to choose, size, time or hold positions, they made no more.</li>
          <li>Hedging with the S&amp;P 500 cost more than it saved. Only {pct(d.partners, 0)} of strong stocks had a fitting weak one to sell short, so that idea stays open.</li>
        </ul></Box>
      <Box title="Momentum, built in different ways" text="$200,000, 50 names, 63 sessions each, after costs. The rows at the size of another account show what only holding more cash would have done.">
        {period}<div className="mt-3 overflow-x-auto">{table(Object.entries(d.accounts).map(([n, x]) => [n, x[p]]))}</div>
        <p className="mt-2">S&amp;P 500 fund: {signedPct(spy.a_year, 1)} a year, swing {pct(spy.swing, 0)}, Sharpe {spy.sharpe.toFixed(2)}, worst fall {signedPct(spy.fall, 0)}. Comparable stocks at random: {signedPct(rnd.a_year.mean, 1)} a year, from {signedPct(rnd.a_year.low, 1)} to {signedPct(rnd.a_year.high, 1)}.</p></Box>
      <Box title="Hedges" text="Each takes out 30% of the market risk of the buys. Hard case: shorts cost the high rate and are called back after 21 sessions.">
        {period}<div className="mt-3 overflow-x-auto">{table(Object.entries(d.hedges).map(([n, x]) => [n, x[p]]))}</div>
        <p className="mt-2">In the matched account only {pct(d.hedges['matched short'].matched[p], 0)} of the buys had a stock sold against them at a time; for the rest the fund took its place.</p></Box>
      <Box title="Where the results came from" text="Percent a year, before compounding. The parts add up to the whole.">
        {period}<div className="mt-3 overflow-x-auto"><table className="w-full"><Head cols={[['Account', true], ...Object.values(PART).map((c) => [c] as [string]), ['All']]} /><tbody>{Object.entries(d.explain).map(([n, x]) => <tr key={n} className="border-t border-gray-100"><td className={tx}>{Cap(n)}</td>{Object.keys(PART).map((c) => <td key={c} className={td}>{x[p].parts[c] ? signedPct(x[p].parts[c], 1) : '—'}</td>)}<td className={`${td} font-medium`}>{signedPct(x[p].all, 1)}</td></tr>)}</tbody></table></div></Box>
      <Box title="With more money" text="The baseline again. An order is at most 1% of a day's trading, and its cost grows with its size.">
        <table className="w-full"><Head cols={[['Account size', true], ['A year, 2017 to 2020'], ['Invested'], ['A year, 2021 to 2026'], ['Invested'], ['Costs a year since 2021']]} /><tbody>{Object.entries(d.capacity).map(([n, x]) => <tr key={n} className="border-t border-gray-100"><td className={tx}>${(+n / 1e6).toLocaleString()} million</td>{[signedPct(x.early.a_year, 1), pct(x.early.exposure, 0), signedPct(x.late.a_year, 1), pct(x.late.exposure, 0), pct(x.late.costs, 1)].map((v, i) => <td key={i} className={td}>{v}</td>)}</tr>)}</tbody></table></Box>
      <Box title="In past sell-offs"><table className="w-full"><Head cols={[['Account', true], ...Object.keys(d.falls).map((c) => [Cap(c)] as [string])]} /><tbody>{Object.keys(Object.values(d.falls)[0]).map((n) => <tr key={n} className="border-t border-gray-100"><td className={tx}>{Cap(n)}</td>{Object.values(d.falls).map((x, i) => <td key={i} className={td}>{signedPct(x[n], 0)}</td>)}</tr>)}</tbody></table></Box>
      <Box title="The ideas" text="Difference with its rough 95% range. An idea holds when the range is above zero in both periods and the chance of luck, corrected for all 13, is under 5%.">
        <table className="w-full"><Head cols={[['Idea', true], ['2017 to 2020'], ['2021 to 2026'], ['Chance of luck'], ['Held']]} /><tbody>{ideas.map(([n, x]) => { const f = UNIT[n] ?? ((y: number) => signedPct(y, Math.abs(y) < 0.001 ? 3 : 2)); return <tr key={n} className="border-t border-gray-100"><td className={tx}>{n}. {x.words}</td>{P.map((q) => <td key={q} className={`${td} ${both(x.early, x.late)}`}>{x[q] ? <>{f(x[q]![0])} <span className="font-normal text-gray-500">({f(x[q]![1])} to {f(x[q]![2])})</span></> : '—'}</td>)}<td className={td}>{pct(x.chance, 1)}</td><td className={td}>{x.held ? 'Yes' : 'No'}</td></tr> })}</tbody></table>
        <p className="mt-2 text-gray-600">Ideas 1, 2, 3, 12 and 13 are differences a day, all but 3 at equal risk. Ideas 4 to 6 are differences between two correlations of forecast and result. 7, 8 and 11 are differences a trade, 9 over 63 sessions.</p></Box>
      <Box title="Waves judged again" text="Before, a stock that stopped having prices after the entry counted as a failed wave, and so did formations that could not have been bought. Now only what was seen counts. The list is that of the 20 best by the learned model.">
        <table className="w-full"><Head cols={[['Sessions, 2021 to 2026', true], ['Called failed, now no label'], ['Right before'], ['Right now'], ['Waves found before'], ['Now'], ['A trade before'], ['Now']]} /><tbody>{Object.entries(d.fixed).map(([h, x]) => <tr key={h} className="border-t border-gray-100"><td className={tx}>{h}</td><td className={td}>{(x.late.outcomes['wrong before, no label now'] as number).toLocaleString()}</td>{[x.late.right, x.late.recall].flatMap((v, i) => v.map((y, j) => <td key={`${i}${j}`} className={td}>{pct(y, 1)}</td>))}{x.late.net.map((y, j) => <td key={j} className={td}>{signedPct(y, 2)}</td>)}</tr>)}</tbody></table></Box>
    </div>
  )
}
