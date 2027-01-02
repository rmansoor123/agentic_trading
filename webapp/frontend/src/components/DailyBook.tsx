import { useState } from 'react'
import { api, type BookPosition, type BookVariant, type LabUniverse } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { Card, Badge, Spinner, ErrorBanner, Empty } from './ui'

const UNIVERSES: { id: LabUniverse; label: string }[] = [
  { id: 'all', label: 'All stocks' },
  { id: 'large', label: 'Large caps ($2B+)' },
]
const VARIANTS: { id: BookVariant; label: string }[] = [
  { id: 'industry_sector_neutral', label: 'Sector-neutral + industry' },
  { id: 'sector_neutral', label: 'Sector-neutral' },
  { id: 'unconstrained', label: 'Unconstrained' },
]

function pct(x: number | null | undefined, digits = 1): string {
  return x == null ? '—' : `${x >= 0 ? '+' : ''}${(x * 100).toFixed(digits)}%`
}
function share(x: number | null | undefined): string {
  return x == null ? '—' : `${Math.round(x * 100)}%`
}

function Toggle<T extends string>({ items, value, onChange }: {
  items: { id: T; label: string }[]; value: T; onChange: (v: T) => void
}) {
  return (
    <div className="inline-flex rounded-lg border border-gray-200 bg-white p-0.5">
      {items.map((u) => (
        <button
          key={u.id}
          onClick={() => onChange(u.id)}
          className={`rounded-md px-3 py-1 text-sm font-medium transition ${
            u.id === value ? 'bg-indigo-600 text-white' : 'text-gray-600 hover:text-gray-900'
          }`}
        >
          {u.label}
        </button>
      ))}
    </div>
  )
}

function Metric({ label, live, replay }: { label: string; live: string; replay: string }) {
  return (
    <div>
      <div className="text-xs text-gray-400">{label}</div>
      <div className="tnum text-lg font-semibold text-gray-900">{live}</div>
      <div className="tnum text-[11px] text-gray-400">replay test {replay}</div>
    </div>
  )
}

function Side({ title, rows, short }: { title: string; rows: BookPosition[]; short: boolean }) {
  return (
    <Card className="p-4">
      <div className="mb-2 flex items-baseline justify-between">
        <div className="text-sm font-semibold text-gray-800">{title}</div>
        <div className="text-xs text-gray-400">{rows.length} names · equal weight</div>
      </div>
      <div className="max-h-[28rem] overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-white text-gray-400">
            <tr>
              <th className="py-1 text-left font-medium">#</th>
              <th className="text-left font-medium">Ticker</th>
              <th className="text-left font-medium">Sector</th>
              <th className="text-right font-medium">Weight</th>
              <th className="text-right font-medium">Beta</th>
              <th className="text-right font-medium">Score</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.ticker} className="border-t border-gray-100">
                <td className="py-1 text-gray-400">{i + 1}</td>
                <td className={`font-medium ${short ? 'text-red-700' : 'text-emerald-700'}`}>{r.ticker}</td>
                <td className="truncate text-gray-500">{r.sector}</td>
                <td className="tnum text-right text-gray-700">{pct(r.weight, 2)}</td>
                <td className="tnum text-right text-gray-500">{r.beta != null ? r.beta.toFixed(2) : '—'}</td>
                <td className="tnum text-right text-gray-500">{r.score != null ? r.score.toFixed(3) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

export default function DailyBook() {
  const [universe, setUniverse] = useState<LabUniverse>('all')
  const [variant, setVariant] = useState<BookVariant>('industry_sector_neutral')
  const { data, loading, error } = useAsync(() => api.book(universe, variant), [universe, variant])

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Toggle items={UNIVERSES} value={universe} onChange={(u) => { setUniverse(u); if (u !== 'all' && variant === 'industry_sector_neutral') setVariant('sector_neutral') }} />
        <Toggle items={universe === 'all' ? VARIANTS : VARIANTS.slice(1)} value={variant} onChange={setVariant} />
      </div>
      {loading && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}
      {data && !loading && (
        data.long.length === 0 ? (
          <Empty message="No book yet — it is built each evening after the ideas." />
        ) : (
          <>
            <Card className="mb-4 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-gray-800">Today&apos;s Book</span>
                    <Badge tone={data.live.status.startsWith('Review due') ? 'green' : 'amber'}>{data.live.status}</Badge>
                  </div>
                  <div className="mt-1 max-w-2xl text-xs leading-relaxed text-gray-500">
                    100 longs and 100 shorts from the lab&apos;s signals, equal weight, hedged with SPY so the
                    book&apos;s beta is zero. Built at the close of {data.as_of}; held from the next open to the
                    open after. Its replay made less than the assumed costs, so it is tracked live and
                    reviewed after {data.review_after} sessions
                    {data.live.days < data.review_after ? ` (${data.live.review_in} to go)` : ''}.
                    {data.live.not_counted ? ` ${data.live.not_counted} earlier ${data.live.not_counted === 1 ? 'session is' : 'sessions are'} left out because we cannot show the book was written before the open.` : ''}
                  </div>
                </div>
                <div className="text-right text-xs text-gray-500">
                  SPY hedge <span className="tnum font-medium text-gray-800">{pct(data.hedge, 1)}</span>
                  <div className="mt-0.5 text-gray-400">of the long side&apos;s value</div>
                </div>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-5">
                <Metric label="Live sessions" live={String(data.live.days)} replay={data.replay_test ? `${data.replay_test.days} days` : '—'} />
                <Metric label="Cumulative" live={pct(data.live.cumulative, 2)}
                        replay={data.replay_test ? `${pct(data.replay_test.ann_return)} / yr` : '—'} />
                <Metric label="Positive days" live={share(data.live.pos_days)} replay={share(data.replay_test?.pos_days)} />
                <Metric label="Positive months" live={data.live.months ? share(data.live.pos_months) : '—'} replay={share(data.replay_test?.pos_months)} />
                <Metric label="Sharpe" live={data.live.sharpe != null ? data.live.sharpe.toFixed(2) : '—'}
                        replay={data.replay_test ? data.replay_test.sharpe.toFixed(2) : '—'} />
              </div>
              {data.live.days === 0 ? (
                <div className="mt-3 text-xs text-gray-500">
                  The first live result lands two sessions after the first book (entry at the next open, exit at the open after).
                </div>
              ) : (
                <div className="mt-3 text-xs text-gray-500">
                  Live since {data.live.first}: book {pct(data.live.cumulative, 2)} vs S&amp;P 500 {pct(data.live.spy_cumulative, 2)}.
                </div>
              )}
              <div className="mt-2 text-[11px] text-gray-400">
                Signals: {data.signals.join(', ') || '—'} · replay of {data.replay ?? '—'}
              </div>
            </Card>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Side title="Longs" rows={data.long} short={false} />
              <Side title="Shorts" rows={data.short} short />
            </div>
          </>
        )
      )}
    </div>
  )
}
