import { useState } from 'react'
import { api, type Move, type MoveLean, type MoversResponse, type TodayMoves } from '../lib/api'
import { todayName, useToday } from '../lib/useToday'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct, mktcap } from '../lib/format'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'
import { News } from '../components/StockBits'
import { plainReason, TodayNote, Why } from '../components/TodayBits'

/** What past moves of this kind did next, as the stock's own return against the average stock. */
function after(e: MoveLean, up: boolean) {
  if (e.fade == null) return '—'
  return signedPct(up ? -e.fade : e.fade)
}

function Lean({ m }: { m: Move }) {
  if (!m.evidence) return <span className="text-xs text-gray-400">No history to compare</span>
  const up = m.ret > 0
  const e = m.evidence['21'].lean ? m.evidence['21'] : m.evidence['5']
  const slight = e.fade != null && Math.abs(e.fade) < 0.01
  const falls = e.lean && (up ? e.lean === 'fade' : e.lean === 'follow')
  return (
    <div>
      {e.lean && slight
        ? <Badge>{falls ? 'Lags slightly' : 'Leads slightly'}</Badge>
        : e.lean
        ? <Badge tone={falls ? 'red' : 'green'}>{falls ? (up ? 'Tends to fall back' : 'Tends to keep lagging') : (up ? 'Tends to keep rising' : 'Tends to recover')}</Badge>
        : <Badge>No clear pattern</Badge>}
      <div className="tnum mt-1 text-xs text-gray-500">
        5 days {after(m.evidence['5'], up)}, 21 days {after(m.evidence['21'], up)}
      </div>
    </div>
  )
}

function Table({ rows, today, day }: { rows: Move[]; today: TodayMoves | null; day: string }) {
  return (
    <table className="w-full min-w-[900px]">
      <thead>
        <tr className="text-xs text-gray-500">
          <th className="py-2 pl-5 pr-2 text-left font-medium">Stock</th><th className="px-2 text-right font-medium">{day}</th>{today?.on && <th className="px-2 text-right font-semibold text-gray-900">{todayName(today)}</th>}
          <th className="px-2 text-right font-medium">Close</th><th className="px-4 text-left font-medium">Why it is here, and why it moved</th>
          <th className="px-2 py-2 pr-5 text-left font-medium">What similar moves did next, against the average stock</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((m) => (
          <tr key={m.ticker} className="border-t border-gray-100 align-top">
            <td className="w-56 py-3 pl-5 pr-2">
              <div className="font-semibold text-gray-900">{m.ticker}</div>
              <div className="max-w-[210px] truncate text-xs text-gray-500" title={m.name}>{m.name}</div>
              <div className="text-xs text-gray-400">{m.market_cap && m.market_cap >= 1e6 ? mktcap(m.market_cap) : ''}</div>
            </td>
            <td className={`tnum w-20 px-2 py-3 text-right text-sm font-semibold ${m.ret > 0 ? 'text-emerald-600' : 'text-red-600'}`}>{signedPct(m.ret, 0)}</td>
            {today?.on && <td className={`tnum w-20 px-2 py-3 text-right text-sm font-semibold ${(today.values[m.ticker]?.move ?? 0) >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>{today.values[m.ticker] ? signedPct(today.values[m.ticker].move, 1) : '—'}</td>}
            <td className="tnum w-24 px-2 py-3 text-right text-sm text-gray-600">{usd(m.close, 2)}</td>
            <td className="px-4 py-3">
              <Why label="Why it's here">{m.ret > 0 ? 'rose' : 'fell'} {Math.abs(m.ret * 100).toFixed(0)}% in one session (needs {(m.market_cap ?? 0) >= 10e9 ? '5% above $10 billion' : '10%'})</Why>
              <Why label="Reason"><span className="font-medium">{plainReason((m.found ?? m).label)}</span></Why>
              {(m.found ?? m).headline && <News h={(m.found ?? m).headline!} />}
            </td>
            <td className="w-64 px-2 py-3 pr-5"><Lean m={m} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Reasons({ data }: { data: MoversResponse }) {
  const cell = (e: MoveLean, up: boolean) => (
    <td className={`tnum px-3 py-2 text-right ${e.lean ? 'font-semibold text-gray-900' : 'text-gray-500'}`}>{after(e, up)}</td>
  )
  return (
    <Card className="mb-5 overflow-x-auto p-5">
      <h2 className="text-sm font-semibold text-gray-900">Does the reason matter?</h2>
      <p className="mb-3 mt-1 max-w-3xl text-sm text-gray-600">
        What 6,500 past moves of 10% or more did next, against the average stock (2021 to 2026). Bold means the pattern held up in our tests. Reasons with fewer than 100 moves are left out.
      </p>
      <table className="w-full max-w-3xl text-sm">
        <thead>
          <tr className="text-xs text-gray-500">
            <th className="py-1 pr-3 text-left font-medium">Reason</th><th className="px-3 text-right font-medium">Moves</th>
            <th className="px-3 text-right font-medium">Next 5 days</th><th className="px-3 text-right font-medium">Next 21 days</th>
          </tr>
        </thead>
        <tbody>
          {data.summary.map((r) => (
            <tr key={r.side + r.reason} className="border-t border-gray-100">
              <td className="py-2 pr-3 text-gray-800">{r.side === 'up' ? 'Jump' : 'Drop'}: {r.label.toLowerCase()}</td>
              <td className="tnum px-3 py-2 text-right text-gray-500">{r['5'].n.toLocaleString()}</td>
              {cell(r['5'], r.side === 'up')}{cell(r['21'], r.side === 'up')}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

export default function Movers() {
  const { data, loading, error } = useAsync(() => api.movers(), [])
  const [side, setSide] = useState<'all' | 'up' | 'down'>('all')
  const today = useToday('movers')
  const rows = (data?.moves ?? []).filter((m) => side === 'all' || (side === 'up') === (m.ret > 0))
  const count = (s: string) => (data?.moves ?? []).filter((m) => s === 'all' || (s === 'up') === (m.ret > 0)).length
  return (
    <div>
      <PageHeader title="News movers" subtitle={data?.available
        ? `Moves of 10%+ (5%+ for companies above $10B) on ${data.as_of}, and the news behind them` : 'Big moves and the news behind them'} />
      {loading && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}
      {data && !data.available && <Empty message="The list is built after the next evening run." />}
      {data?.available && (
        <>
          <div role="note" className="mb-5 rounded-lg border border-gray-200 bg-white px-4 py-3 text-sm text-gray-700">
            <span className="font-semibold">What we found: </span>
            jumps of 10%+ without earnings news tended to fall back over the next month. Big drops did not bounce on average, and moves on earnings showed no pattern. These are averages: single stocks can keep running, so this is not a trade list.
          </div>
          <div className="mb-4"><TodayNote t={today} /></div>
          <div className="mb-4 flex gap-2">
            {(['all', 'up', 'down'] as const).map((s) => (
              <button key={s} type="button" aria-pressed={side === s} onClick={() => setSide(s)}
                className={`rounded-lg border px-3 py-1.5 text-sm font-medium ${side === s ? 'border-indigo-600 bg-indigo-50 text-indigo-700' : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}>
                {s === 'all' ? 'All' : s === 'up' ? 'Jumps' : 'Drops'} {count(s)}
              </button>
            ))}
          </div>
          <Card className="mb-5 overflow-x-auto">{rows.length ? <Table rows={rows} today={today} day={data.as_of.slice(5)} /> : <Empty message="No big moves." />}</Card>
          {data.summary.length > 0 && <Reasons data={data} />}
        </>
      )}
    </div>
  )
}
