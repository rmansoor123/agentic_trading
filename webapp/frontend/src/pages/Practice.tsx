import { useState } from 'react'
import { api, type PracticeTotals, type PracticeTrade } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct } from '../lib/format'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'

function day(d: string | null): string {
  return d ? new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : '—'
}
const money = (n: number) => `${n < 0 ? '-' : '+'}${usd(Math.abs(n))}`
const tone = (n: number | null | undefined) => (n == null ? 'text-gray-900' : n >= 0 ? 'text-emerald-700' : 'text-red-700')

function Totals({ t, stake }: { t: PracticeTotals; stake: number }) {
  if (!t.closed) {
    return <p className="mt-2 text-sm text-gray-600">No trade has closed yet. {t.open > 0
      ? <>The {t.open} open trades stand at <span className={`tnum font-semibold ${tone(t.open_dollars)}`}>{money(t.open_dollars)}</span>.</> : null}</p>
  }
  const cells: [string, string, number | null][] = [
    ['Closed trades', String(t.closed), null], ['Total made', money(t.dollars ?? 0), t.dollars ?? 0],
    ['Average trade', signedPct(t.ret ?? 0), t.ret ?? 0], ['Against the S&P', signedPct(t.vs_spy ?? 0), t.vs_spy ?? 0],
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

function Row({ t, short, save }: { t: PracticeTrade; short: boolean; save: (t: PracticeTrade, v: boolean | null) => void }) {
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
      {short && <td className="py-2 pl-4 pr-5">
        <div className="flex gap-1" role="group" aria-label={`Can you short ${t.ticker} at your broker?`}>
          {([['Yes', true], ['No', false]] as [string, boolean][]).map(([label, v]) => (
            <button key={label} type="button" aria-pressed={t.can_short === v} onClick={() => save(t, t.can_short === v ? null : v)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium ${t.can_short === v
                ? (v ? 'border-emerald-600 bg-emerald-50 text-emerald-700' : 'border-red-600 bg-red-50 text-red-700')
                : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}>{label}</button>
          ))}
        </div>
      </td>}
    </tr>
  )
}

export default function Practice() {
  const { data, loading, error, reload } = useAsync(() => api.practice(), [])
  const [pick, setPick] = useState('buys')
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
  const t = data?.tracks?.find((x) => x.key === pick) ?? data?.tracks?.[0]
  const lists = [...new Set(t?.trades.map((x) => x.as_of) ?? [])]
  return (
    <div>
      <PageHeader title="Practice trades" subtitle="Every name on each list, traded at the next open and closed after 5 sessions. No real money.">
        {data?.available && t && <Badge tone="gray">List {t.lists} of {data.lists_needed}</Badge>}
      </PageHeader>
      {loading && !data && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}
      {problem && <div className="mb-4"><ErrorBanner message={problem} /></div>}
      {data && !data.available && <Empty message="The log starts with the next evening run." />}
      {data?.available && t && (
        <>
          <div className="mb-4 flex gap-2">
            {data.tracks.map((x) => (
              <button key={x.key} type="button" aria-pressed={x.key === t.key} onClick={() => setPick(x.key)}
                className={`rounded-lg border px-3 py-1.5 text-sm font-medium ${x.key === t.key ? 'border-indigo-600 bg-indigo-50 text-indigo-700' : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}>{x.label}</button>
            ))}
          </div>
          <div role="note" className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            <span className="font-semibold">{t.rule}. </span>
            Replayed over 13 years: {signedPct(t.past.vs_spy)} against the S&amp;P per list, {Math.round(t.past.win * 100)}% of trades gained.
            The worst trade lost {Math.round(-t.past.worst * 100)}% and the worst list {Math.round(-t.past.worst_list * 100)}%{t.side === 'short' ? ', because a stock you short can rise without limit' : ''}.
            {!t.proven && ' Not proven: it gained in every period, but did not reliably beat the S&P.'}
          </div>
          <Card className="mb-5 p-5">
            <h2 className="text-sm font-semibold text-gray-900">All practice trades</h2>
            <Totals t={t.totals} stake={data.stake} />
          </Card>
          {t.side === 'short' && <Card className="mb-5 p-5">
            <h2 className="text-sm font-semibold text-gray-900">Only the ones you could really short</h2>
            {t.shortable.checked === 0
              ? <p className="mt-2 text-sm text-gray-600">Look each name up at your broker and mark Yes or No below. A result you could not have traded does not count.</p>
              : <><p className="mt-1 text-sm text-gray-600">{t.shortable.yes} of {t.shortable.checked} names you checked can be shorted.</p>
                {t.shortable.yes > 0 && <Totals t={t.shortable.totals} stake={data.stake} />}</>}
          </Card>}
          {lists.map((d) => (
            <Card key={d} className="mb-5 overflow-x-auto">
              <h2 className="px-5 pb-1 pt-4 text-sm font-semibold text-gray-900">List of {day(d)}</h2>
              <table className="w-full min-w-[860px]">
                <thead>
                  <tr className="text-xs text-gray-500">
                    <th className="py-2 pl-5 pr-2 text-left font-medium">Stock</th><th className="px-2 text-left font-medium">Status</th>
                    <th className="px-2 text-right font-medium">{t.side === 'long' ? 'Bought at' : 'Shorted at'}</th><th className="px-2 text-right font-medium">Now / closed at</th>
                    <th className="px-2 text-right font-medium">Gain</th><th className="px-2 text-right font-medium">Against S&amp;P</th>
                    <th className="px-2 text-right font-medium">Worst point</th>{t.side === 'short' && <th className="pl-4 pr-5 text-left font-medium">Can you short it?</th>}
                  </tr>
                </thead>
                <tbody>{t.trades.filter((x) => x.as_of === d).map((x) => <Row key={x.ticker} t={x} short={t.side === 'short'} save={save} />)}</tbody>
              </table>
            </Card>
          ))}
        </>
      )}
    </div>
  )
}
