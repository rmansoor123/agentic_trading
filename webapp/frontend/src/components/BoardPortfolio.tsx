import { useState } from 'react'
import type { BoardResponse, DeskPage, LeadRow, ShadowAccount } from '../lib/api'
import { pct, signedPct, usd } from '../lib/format'
import { Box, Choose, Head, td, tx } from './Research'

const NAMES: Record<string, string> = { together: 'Buys and shorts together', buy: 'Buys, paper candidates', 'buy all': 'Buys, all candidates', short: 'Shorts' }
const IN: Record<string, string> = { buy: 'the account of the paper candidates', 'buy all': 'the account of all buys', short: 'the short account' }
const day = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
const WORD: Record<string, string> = { decided: 'Ordered', 'passed over': 'Passed over', filled: 'Bought', 'not filled': 'Not filled', 'no order': 'No order' }

/** The one thing of the portfolio that belongs in the list. */
export function FitMark({ r }: { r: LeadRow }) {
  const f = r.portfolio?.fit
  return f ? <><br /><span className={f.suits ? 'text-gray-500' : 'text-amber-800'}>{f.held ? 'In the account' : f.suits ? 'Fits the account' : 'Too much risk'}</span></> : null
}

/** Five questions with five answers, never one score. */
export function Five({ d, r }: { d: BoardResponse; r: LeadRow }) {
  const a = r.portfolio!.answers, f = r.portfolio!.fit, q = d.paper.portfolio?.questions ?? {}
  return (
    <div className="lg:col-span-2"><h4 className="font-semibold text-gray-900">Five separate questions</h4>
      <dl className="mt-1 grid gap-x-4 gap-y-1 sm:grid-cols-[16rem_1fr]">{Object.entries(a).map(([k, x]) => <div key={k} className="contents"><dt>{q[k] ?? k}</dt><dd><span className={`font-medium ${x.ok ? 'text-emerald-700' : x.ok === false ? 'text-gray-900' : 'text-gray-500'}`}>{x.ok ? 'Yes' : x.ok === false ? 'No' : 'Not known'}</span>. {x.text.replace(/^(Yes, |No\. |Not now: |Not yet: )/, '').replace(/^./, (c) => c.toUpperCase())}.</dd></div>)}</dl>
      {f && <p className="mt-2 text-gray-600">In {IN[f.account]}, {pct(f.size, 0)} in this stock would bring the expected swing to {pct(f.volatility, 1)} a year ({signedPct(f.adds, 1)}), its sector to {pct(f.sector, 0)} and the account to {f.beta.toFixed(2)} times the market. It moves {f.alike > 0.4 ? 'much' : f.alike > 0.15 ? 'somewhat' : 'hardly'} like what is there (correlation {f.alike.toFixed(2)}).{f.book && <> {WORD[f.book.what] ?? f.book.what} on {day(f.book.on)}{f.book.shares ? `, ${f.book.shares.toLocaleString()} shares` : ''}{f.book.note ? `: ${f.book.note}` : ''}.</>}</p>}
    </div>
  )
}

/** What the accounts carry as a whole, what could hurt them, and where their result came from. */
export function Whole({ d, p }: { d: BoardResponse; p: DeskPage }) {
  const [who, setWho] = useState('together'), all = p.accounts, k = all[who] ? who : Object.keys(all)[0], a = all[k]
  const some = Object.values(all).some((x) => x.positions > 0), names = Object.keys(NAMES).filter((n) => all[n]), v = (x: number | null | undefined, f: (y: number) => string) => (x == null ? '—' : f(x))
  const held = (a.positions ?? 0) - (a.waiting ?? 0), over = (x: number | undefined, m: number) => (x != null && Math.abs(x) > m ? 'text-amber-800 font-medium' : '')
  return (
    <Box title="The accounts as a whole" text={`What the simulated accounts hold and have ordered for ${day(d.trade_date)}. Buys and shorts can be added up; the account of all buys holds the same buys again, so it stays apart.`}>
      {!some ? <p>Nothing is held or ordered.</p> : <>
        <table className="w-full"><Head cols={[['Account', true], ['Stocks'], ['Bought'], ['Sold short'], ['Expected swing a year'], ['Times the market'], ['Largest sector'], ['Separate bets'], ['Worst day of the last half year'], ['Sessions to sell']]} /><tbody>{names.map((n) => { const x = all[n]; return <tr key={n} className="border-t border-gray-100"><td className={tx}>{NAMES[n]}</td><td className={td}>{x.positions}</td><td className={td}>{v(x.bought, (y) => pct(y, 0))}</td><td className={td}>{v(x.sold_short, (y) => pct(-y, 0))}</td>
          <td className={`${td} ${over(x.volatility, p.limits.volatility)}`}>{v(x.volatility, (y) => pct(y, 1))}</td><td className={`${td} ${over(x.beta, p.limits.beta)}`}>{v(x.beta, (y) => y.toFixed(2))}</td><td className={`${td} whitespace-nowrap`}>{x.sectors?.[0] ? `${x.sectors[0][0]} ${pct(x.sectors[0][1], 0)}` : '—'}</td><td className={td}>{v(x.bets, (y) => y.toFixed(0))}</td><td className={td}>{v(x.worst_day, (y) => signedPct(y, 1))}</td><td className={td}>{v(x.days_to_sell, (y) => (y < 1 ? 'under 1' : y.toFixed(1)))}</td></tr> })}</tbody></table>
        <p className="mt-1 text-gray-600">Separate bets: how many unrelated positions would carry the same risk. The worst day is that of today&apos;s positions on past days. A position should not bring an account over {pct(p.limits.volatility, 0)} expected swing, {p.limits.beta.toFixed(1)} times the market or {pct(p.limits.sector, 0)} in a sector.</p>
        <div className="mt-4"><Choose label="Account" value={k} onChange={setWho} options={names.map((n) => [n, NAMES[n]] as [string, string])} /></div>
        {a.positions > 0 ? <div className="mt-3 grid gap-x-8 gap-y-4 lg:grid-cols-2">
          <table className="w-full"><Head cols={[['If this happened', true], ['The account would make']]} /><tbody>{a.stress?.map((s) => <tr key={s.what} className="border-t border-gray-100"><td className={tx}>{s.what}</td><td className={td}>{signedPct(s.result, 1)}</td></tr>)}</tbody></table>
          <div><table className="w-full"><Head cols={[['If a past sell-off came again', true], ['S&P 500 fund'], ['The account']]} /><tbody>{a.replay?.map((s) => <tr key={s.what} className="border-t border-gray-100"><td className={tx}>{s.what[0].toUpperCase() + s.what.slice(1)}{s.known < 0.9 && <span className="text-gray-500">, {pct(1 - s.known, 0)} estimated</span>}</td><td className={td}>{signedPct(s.spy, 1)}</td><td className={td}>{signedPct(s.result, 1)}</td></tr>)}</tbody></table>
            <p className="mt-1 text-gray-600">With what each stock did then. Estimated: not listed then, so it falls with the market.</p></div>
          <p className="lg:col-span-2">{held} held, {a.waiting} ordered. Most of the risk comes from {a.drives?.map((x) => `${x.ticker} ${pct(x.share, 0)}`).join(', ')}. Largest industries: {a.industries?.map(([n, x]) => `${n} ${pct(x, 0)}`).join(', ')}.{a.reports ? ` ${a.reports} of these companies report earnings within five sessions.` : ''}{a.stale ? ` ${a.stale} had no price today.` : ''}{a.unresolved ? ` ${a.unresolved} have a price that cannot be trusted.` : ''}{a.on_both_sides?.length ? ` Bought and sold short at once, so it cancels out: ${a.on_both_sides.join(', ')}.` : ''}</p>
        </div> : <p className="mt-3">Nothing is held or ordered here.</p>}
        {k !== 'together' && (a.from ? <p className="mt-3">Result so far {usd(a.from.all)}: market {usd(a.from.market)}, sectors {usd(a.from.sector)}, the stocks themselves {usd(a.from.stock)}, entries and exits {usd(a.from.trades)}, costs {usd(a.from.costs)}, borrowing {usd(a.from.borrowing)}.</p> : <p className="mt-3">Where the result comes from is shown after the first session.</p>)}
      </>}
    </Box>
  )
}

/** The frozen momentum accounts of phase 9. */
export function Followed({ f }: { f: Record<string, ShadowAccount> }) {
  const one = Object.values(f)[0]
  return (
    <Box title="Five momentum accounts, followed forward" text={`The rules of Phase 9, frozen on ${day(one.since)}, $200,000 each. They show whether the past differences between them come back. They decide nothing on this page, and nothing is concluded before 60 evenings written in time; there ${one.evenings === 1 ? 'is 1' : `are ${one.evenings}`}.${one.missed?.length ? ` Missed evenings: ${one.missed.map(day).join(', ')}. Nothing was decided on them and nothing is made up for them.` : ''}`}>
      <table className="w-full"><Head cols={[['Account', true], ['Worth now'], ['Result'], ['S&P 500 fund'], ['Worst fall'], ['Stocks'], ['Bought at the next open'], ['Sold short'], ['Costs and borrowing']]} /><tbody>{Object.entries(f).map(([k, x]) => <tr key={k} className="border-t border-gray-100"><td className={tx}>{x.words}</td><td className={td}>{usd(x.equity)}</td><td className={td}>{signedPct(x.result, 1)}</td><td className={td}>{signedPct(x.spy, 1)}</td><td className={td}>{signedPct(x.fall, 1)}</td><td className={td}>{x.names}</td><td className={td}>{pct(x.next_bought, 0)}</td><td className={td}>{pct(-x.next_sold, 0)}</td><td className={td}>{usd(x.fees + x.borrowed)}</td></tr>)}</tbody></table>
    </Box>
  )
}
