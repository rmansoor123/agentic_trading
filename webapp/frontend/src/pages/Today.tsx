import { useEffect, useState } from 'react'
import { BarChart, Bar, XAxis, YAxis, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import { api, type Recommendation, type DailyReport } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, pct, signedPct, num } from '../lib/format'
import { Card, PageHeader, DirectionBadge, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'

export default function Today() {
  const dates = useAsync(() => api.dates(), [])
  const [asOf, setAsOf] = useState<string>('')

  useEffect(() => {
    if (dates.data && dates.data.length && !asOf) setAsOf(dates.data[dates.data.length - 1])
  }, [dates.data, asOf])

  // don't fetch until a date is chosen (avoids a 422 with an empty as_of on first paint)
  const report = useAsync(() => asOf ? api.today(asOf) : new Promise<DailyReport>(() => {}), [asOf])
  const [selected, setSelected] = useState<string | null>(null)

  const recs = report.data?.recommendations ?? []
  const sel = recs.find((r) => r.ticker === selected) ?? recs[0]

  return (
    <div>
      <PageHeader title="Today" subtitle={asOf ? `Recommendations as of ${asOf}` : 'Daily recommendations'}>
        {dates.data && (
          <select
            value={asOf}
            onChange={(e) => { setAsOf(e.target.value); setSelected(null) }}
            className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
          >
            {dates.data.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        )}
      </PageHeader>

      {report.loading && <Spinner label="Running the engine…" />}
      {report.error && <ErrorBanner message={report.error} />}

      {report.data && (
        <>
          <div className="mb-6 flex flex-wrap items-center gap-3 rounded-xl bg-emerald-600 px-5 py-4 text-white">
            <span className="font-medium">{report.data.summary}</span>
            <span className="ml-auto flex items-center gap-2">
              <Badge tone={report.data.risk_status === 'within limits' ? 'green' : 'red'}>
                risk {report.data.risk_status}
              </Badge>
              {report.data.survivorship_biased && (
                <span className="inline-flex items-center rounded-md bg-amber-400/90 px-2 py-0.5 text-xs font-semibold text-amber-950">
                  ⚠ survivorship-biased
                </span>
              )}
            </span>
          </div>

          {recs.length === 0 ? (
            <Empty message="No recommendations for this date." />
          ) : (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.5fr_1fr]">
              <RankTable recs={recs} selected={sel?.ticker} onSelect={setSelected} />
              {sel && <DetailPanel rec={sel} />}
            </div>
          )}
        </>
      )}
    </div>
  )
}

function RankTable({ recs, selected, onSelect }: {
  recs: Recommendation[]; selected?: string; onSelect: (t: string) => void
}) {
  return (
    <Card className="overflow-hidden">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-400">
            <th className="px-4 py-3 font-medium">#</th>
            <th className="px-4 py-3 font-medium">Ticker</th>
            <th className="px-4 py-3 font-medium">Dir</th>
            <th className="px-4 py-3 text-right font-medium">Score</th>
            <th className="px-4 py-3 text-right font-medium">Size</th>
            <th className="px-4 py-3 text-right font-medium">Stop</th>
          </tr>
        </thead>
        <tbody>
          {recs.map((r) => {
            const active = r.ticker === selected
            return (
              <tr
                key={r.ticker}
                onClick={() => onSelect(r.ticker)}
                className={`cursor-pointer border-b border-gray-50 transition-colors ${
                  active ? 'bg-indigo-50' : 'hover:bg-gray-50'
                }`}
              >
                <td className="tnum px-4 py-3 text-gray-400">{r.rank}</td>
                <td className="px-4 py-3">
                  <div className="font-semibold text-gray-900">{r.ticker}</div>
                  <div className="text-xs text-gray-400">{r.sector}</div>
                </td>
                <td className="px-4 py-3"><DirectionBadge dir={r.direction} /></td>
                <td className="tnum px-4 py-3 text-right text-gray-700">{num(r.score, 1)}</td>
                <td className="tnum px-4 py-3 text-right text-gray-700">
                  {r.suggested_weight > 0 ? pct(r.suggested_weight) : '—'}
                </td>
                <td className="tnum px-4 py-3 text-right text-gray-700">
                  {r.stop != null ? usd(r.stop, 2) : '—'}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </Card>
  )
}

function DetailPanel({ rec }: { rec: Recommendation }) {
  const contribData = Object.entries(rec.contributions)
    .map(([k, v]) => ({ name: k.replace(/_/g, ' '), value: Number(v.toFixed(2)) }))
  return (
    <Card className="sticky top-8 h-fit p-6">
      <div className="flex items-baseline justify-between">
        <div>
          <div className="text-lg font-bold text-gray-900">{rec.ticker}</div>
          <div className="text-xs text-gray-400">{rec.name}</div>
        </div>
        <DirectionBadge dir={rec.direction} />
      </div>

      <div className="mt-5 grid grid-cols-2 gap-4 text-sm">
        <Field label="Price" value={usd(rec.current_price, 2)} />
        <Field label="Composite score" value={num(rec.score, 1)} />
        <Field label="Suggested size" value={rec.suggested_weight > 0
          ? `${pct(rec.suggested_weight)} · ${usd(rec.suggested_dollars)}` : '—'} />
        <Field label="Stop" value={rec.stop != null ? usd(rec.stop, 2) : '—'} />
        <Field label="Recent return" value={signedPct(rec.recent_return)}
          tone={rec.recent_return >= 0 ? 'good' : 'bad'} />
        <Field label="Sector" value={rec.sector} />
      </div>

      <div className="mt-6">
        <div className="mb-2 text-xs font-medium uppercase tracking-wide text-gray-400">
          Strategy contributions
        </div>
        <ResponsiveContainer width="100%" height={140}>
          <BarChart data={contribData} layout="vertical" margin={{ left: 8, right: 16 }}>
            <XAxis type="number" hide />
            <YAxis type="category" dataKey="name" width={96}
              tick={{ fontSize: 12, fill: '#6b7280' }} axisLine={false} tickLine={false} />
            <Tooltip cursor={{ fill: '#f3f4f6' }} />
            <Bar dataKey="value" radius={[0, 4, 4, 0]}>
              {contribData.map((d, i) => (
                <Cell key={i} fill={d.value >= 0 ? '#059669' : '#dc2626'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}

function Field({ label, value, tone = 'default' }: {
  label: string; value: string; tone?: 'default' | 'good' | 'bad'
}) {
  const cls = tone === 'good' ? 'text-emerald-600' : tone === 'bad' ? 'text-red-600' : 'text-gray-900'
  return (
    <div>
      <div className="text-xs text-gray-400">{label}</div>
      <div className={`tnum mt-0.5 font-medium ${cls}`}>{value}</div>
    </div>
  )
}
