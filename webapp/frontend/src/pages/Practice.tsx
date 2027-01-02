import { useState } from 'react'
import { api, type PlanTrack, type PlanTrade, type PracticeTrade } from '../lib/api'
import { Stamp } from '../components/Register'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct } from '../lib/format'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'

function day(d: string | null): string {
  return d ? new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : '—'
}
const money = (n: number) => `${n < 0 ? '-' : '+'}${usd(Math.abs(n))}`
const tone = (n: number | null | undefined) => (n == null ? 'text-gray-900' : n >= 0 ? 'text-emerald-700' : 'text-red-700')

function Totals({ t, stake }: { t: PlanTrack['totals']; stake: number }) {
  if (!t.closed) {
    return <p className="mt-2 text-sm text-gray-600">No trade has closed yet. {t.waiting > 0 && `${t.waiting} wait for the next open. `}{t.open > 0
      ? <>The {t.open} open trades stand at <span className={`tnum font-semibold ${tone(t.open_dollars)}`}>{money(t.open_dollars)}</span>.</> : null}</p>
  }
  const cells: [string, string, number | null][] = [
    ['Closed trades', String(t.closed), null], ['Total made', money(t.dollars ?? 0), t.dollars ?? 0],
    ['Average trade', signedPct(t.ret ?? 0), t.ret ?? 0], ...(t.vs_spy == null ? [] : [['Against the S&P', signedPct(t.vs_spy), t.vs_spy] as [string, string, number | null]]),
    ['Trades that gained', `${Math.round((t.win ?? 0) * 100)}%`, null], ['Worst trade', signedPct(t.worst ?? 0, 0), t.worst ?? 0],
  ]
  return (
    <>
      <div className="mt-3 grid grid-cols-2 gap-4 md:grid-cols-6">
        {cells.map(([k, v, n]) => (
          <div key={k}><div className="text-xs text-gray-500">{k}</div><div className={`tnum text-xl font-semibold ${tone(n)}`}>{v}</div></div>
        ))}
      </div>
      <p className="mt-3 text-xs text-gray-500">
        Dollars assume {usd(stake)} in every trade. {t.open} open trades stand at {money(t.open_dollars)}.
      </p>
    </>
  )
}

function Row({ t, save }: { t: PracticeTrade; save: (t: PracticeTrade, v: boolean | null) => void }) {
  const status = { waiting: 'Waiting for the open', open: `Day ${t.days} of 5`, closed: `Closed ${day(t.exit_date)}`, no_fill: 'Did not trade' }[t.status]
  return (
    <tr className="border-t border-gray-100 text-sm">
      <td className="py-2.5 pl-5 pr-2"><span className="font-semibold text-gray-900">{t.ticker}</span>
        <div className="max-w-[200px] truncate text-xs text-gray-500" title={t.name}>{t.name}</div></td>
      <td className="px-2"><Badge tone={t.status === 'open' ? 'indigo' : 'gray'}>{status}</Badge></td>
      <td className="tnum px-2 text-right text-gray-700">{t.entry == null ? '—' : usd(t.entry, 2)}</td>
      <td className="tnum px-2 text-right text-gray-700">{t.last == null ? '—' : usd(t.last, 2)}</td>
      <td className={`tnum px-2 text-right font-medium ${tone(t.ret)}`}>{t.ret == null ? '—' : signedPct(t.ret)}</td>
      <td className={`tnum px-2 text-right ${tone(t.vs_spy)}`}>{t.vs_spy == null ? '—' : signedPct(t.vs_spy)}</td>
      <td className="tnum px-2 text-right text-gray-600">{t.worst == null ? '—' : signedPct(t.worst, 0)}</td>
      <td className="py-2 pl-4 pr-5">
        <div className="flex gap-1" role="group" aria-label={`Can you short ${t.ticker} at your broker?`}>
          {([['Yes', true], ['No', false]] as [string, boolean][]).map(([label, v]) => (
            <button key={label} type="button" aria-pressed={t.can_short === v} onClick={() => save(t, t.can_short === v ? null : v)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium ${t.can_short === v
                ? (v ? 'border-emerald-600 bg-emerald-50 text-emerald-700' : 'border-red-600 bg-red-50 text-red-700')
                : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}>{label}</button>
          ))}
        </div>
      </td>
    </tr>
  )
}

function Leg({ side, ticker, name, leg }: { side: 'Buy' | 'Short'; ticker: string; name: string; leg?: { entry: number; last: number; ret: number } }) {
  return (
    <div className="flex items-baseline gap-2">
      <span className={`w-9 text-xs font-semibold ${side === 'Buy' ? 'text-emerald-800' : 'text-red-800'}`}>{side}</span>
      <span className="font-semibold text-gray-900">{ticker}</span><span className="max-w-[260px] truncate text-xs text-gray-500" title={name}>{name.split(' - ')[0]}</span>
      {leg && <span className="tnum ml-auto text-xs text-gray-600">{usd(leg.entry, 2)} → {usd(leg.last, 2)} <span className={tone(leg.ret)}>{signedPct(leg.ret)}</span></span>}
    </div>
  )
}

function Plan({ t, stake, hold }: { t: PlanTrack; stake: number; hold: number }) {
  const pair = t.key === 'pairs', lists = [...new Set(t.trades.map((x) => x.as_of))]
  const status = (x: PlanTrade) => ({ waiting: 'Waiting for the open', open: `Day ${x.days} of ${hold}`, closed: `Closed ${day(x.exit_date)}`, no_fill: 'Did not trade' })[x.status]
  return (
    <>
      <div role="note" className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
        <span className="font-semibold">{t.rule}. </span>
        <Stamp k={pair ? 'practice.pairs' : 'practice.dips'} /> In our test since {t.past.since}, {Math.round(t.past.win * 100)}% of trades gained and the average trade made {signedPct(t.past.ret)}{t.past.vs_spy != null && `, ${signedPct(t.past.vs_spy)} more than the S&P 500, which could still be luck`}. The worst lost {Math.round(-t.past.worst * 100)}%.
      </div>
      <Card className="mb-5 p-5">
        <h2 className="text-sm font-semibold text-gray-900">All {pair ? 'pairs' : 'dip buys'}</h2>
        <Totals t={t.totals} stake={stake} />
        <p className="mt-2 text-xs text-gray-500">Entered at the next open, closed {hold} sessions later{pair ? `, with ${usd(stake)} on each side` : ''}. A name still in a trade is not entered again.</p>
      </Card>
      {!lists.length && <Empty message="Nothing has matched since the log started." />}
      {lists.map((d) => (
        <Card key={d} className="mb-5 overflow-x-auto">
          <h2 className="px-5 pb-1 pt-4 text-sm font-semibold text-gray-900">From the close of {day(d)}</h2>
          <table className="w-full min-w-[720px] text-sm">
            <thead><tr className="text-xs text-gray-500"><th className="py-2 pl-5 pr-2 text-left font-medium">Trade</th><th className="px-2 text-left font-medium">Status</th>
              <th className={`text-right font-medium ${pair ? 'pl-2 pr-5' : 'px-2'}`}>Gain</th>{!pair && <th className="pl-2 pr-5 text-right font-medium">Against S&amp;P</th>}</tr></thead>
            <tbody>{t.trades.filter((x) => x.as_of === d).map((x) => (
              <tr key={x.buy + x.short} className="border-t border-gray-100">
                <td className="space-y-1 py-2.5 pl-5 pr-2"><Leg side="Buy" ticker={x.buy} name={x.buy_name} leg={x.legs[0]} />{x.short && <Leg side="Short" ticker={x.short} name={x.short_name} leg={x.legs[1]} />}</td>
                <td className="px-2"><Badge tone={x.status === 'open' ? 'indigo' : 'gray'}>{status(x)}</Badge></td>
                <td className={`tnum text-right font-medium ${tone(x.ret)} ${pair ? 'pl-2 pr-5' : 'px-2'}`}>{x.ret == null ? '—' : signedPct(x.ret)}</td>
                {!pair && <td className={`tnum pl-2 pr-5 text-right ${tone(x.vs_spy)}`}>{x.vs_spy == null ? '—' : signedPct(x.vs_spy)}</td>}
              </tr>))}</tbody>
          </table>
        </Card>
      ))}
    </>
  )
}

export default function Practice() {
  const plans = useAsync(() => api.practicePlans(), [])
  const { data, loading, error, reload } = useAsync(() => api.practice(), [])
  const [pick, setPick] = useState('dips')
  const [problem, setProblem] = useState<string | null>(null)
  async function save(t: PracticeTrade, v: boolean | null) {
    setProblem(null)
    try {
      await api.practiceBorrow(t.as_of, t.ticker, v)
      reload()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  const plan = plans.data?.tracks?.find((x) => x.key === pick)
  const t = plan ? undefined : data?.tracks?.find((x) => x.key === pick) ?? data?.tracks?.[0]
  const tabs = [...(plans.data?.tracks ?? []), ...(data?.tracks ?? []).map((x) => ({ ...x, label: `Shorts: ${x.label.toLowerCase()}` }))]
  const on = plan?.key ?? t?.key
  const lists = [...new Set(t?.trades.map((x) => x.as_of) ?? [])]
  return (
    <div>
      <PageHeader title="Practice trades" subtitle="Buys, pairs and shorts entered at the next open, to see what the rules really do. No real money.">
        {data?.available && t && <Badge tone="gray">List {t.lists} of {data.lists_needed}</Badge>}
      </PageHeader>
      {(loading || plans.loading) && <Spinner />}
      {plans.error && <ErrorBanner message={String(plans.error)} />}
      {error && <ErrorBanner message={String(error)} />}
      {problem && <div className="mb-4"><ErrorBanner message={problem} /></div>}
      {data && !data.available && <Empty message="The log starts with the next evening run." />}
      {!plans.loading && tabs.length > 0 && (
          <div className="mb-4 flex flex-wrap gap-2">
            {tabs.map((x) => (
              <button key={x.key} type="button" aria-pressed={x.key === on} onClick={() => setPick(x.key)}
                className={`rounded-lg border px-3 py-1.5 text-sm font-medium ${x.key === on ? 'border-indigo-600 bg-indigo-50 text-indigo-700' : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}>{x.label}</button>
            ))}
          </div>
      )}
      {plan && plans.data && <Plan t={plan} stake={plans.data.stake} hold={plans.data.hold} />}
      {!plans.loading && data?.available && t && (
        <>
          <div role="note" className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            <span className="font-semibold">{t.rule}. </span>
            Replayed over 13 years: {signedPct(t.past.vs_spy)} against the S&amp;P per list before costs, {Math.round(t.past.win * 100)}% of trades gained.{t.past.net != null && <> After costs it was {signedPct(t.past.net)} a trade ahead of the average stock, all of it since 2020.</>}
            The worst trade lost {Math.round(-t.past.worst * 100)}% and the worst list {Math.round(-t.past.worst_list * 100)}%, because a stock you short can rise without limit.
          </div>
          <Card className="mb-5 p-5">
            <h2 className="text-sm font-semibold text-gray-900">All practice trades</h2>
            <Totals t={t.totals} stake={data.stake} />
          </Card>
          <Card className="mb-5 p-5">
            <h2 className="text-sm font-semibold text-gray-900">Only the ones you could really short</h2>
            {t.shortable.checked === 0
              ? <p className="mt-2 text-sm text-gray-600">Look each name up at your broker and mark Yes or No below. A result you could not have traded does not count.</p>
              : <><p className="mt-1 text-sm text-gray-600">{t.shortable.yes} of {t.shortable.checked} names you checked can be shorted.</p>
                {t.shortable.yes > 0 && <Totals t={t.shortable.totals} stake={data.stake} />}</>}
          </Card>
          {lists.map((d) => (
            <Card key={d} className="mb-5 overflow-x-auto">
              <h2 className="px-5 pb-1 pt-4 text-sm font-semibold text-gray-900">List of {day(d)}</h2>
              <table className="w-full min-w-[860px]">
                <thead>
                  <tr className="text-xs text-gray-500">
                    <th className="py-2 pl-5 pr-2 text-left font-medium">Stock</th><th className="px-2 text-left font-medium">Status</th>
                    <th className="px-2 text-right font-medium">Shorted at</th><th className="px-2 text-right font-medium">Now / closed at</th>
                    <th className="px-2 text-right font-medium">Gain</th><th className="px-2 text-right font-medium">Against S&amp;P</th>
                    <th className="px-2 text-right font-medium">Worst point</th><th className="pl-4 pr-5 text-left font-medium">Can you short it?</th>
                  </tr>
                </thead>
                <tbody>{t.trades.filter((x) => x.as_of === d).map((x) => <Row key={x.ticker} t={x} save={save} />)}</tbody>
              </table>
            </Card>
          ))}
        </>
      )}
    </div>
  )
}
