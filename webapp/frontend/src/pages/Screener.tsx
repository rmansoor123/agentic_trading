import { useMemo, useState } from 'react'
import { api, type Lead, type LeadFilters } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct, mktcap } from '../lib/format'
import { PageHeader, Card, DirectionBadge, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'
import FilterBar from '../components/FilterBar'
import SecurityCard from '../components/SecurityCard'

const DRIVER_LABEL: Record<string, string> = {
  momentum: 'Mom', ma_crossover: 'Trend', mean_reversion: 'MeanRev',
}

function drivers(lead: Lead): string {
  // Use top_contributors (scored shape) if available; fall back to legacy contributions
  if (lead.top_contributors && lead.top_contributors.length) {
    return lead.top_contributors
      .slice(0, 2)
      .map((c) => `${DRIVER_LABEL[c.factor] ?? c.factor.replace(/_/g, ' ')} ${c.value >= 0 ? '▲' : '▼'}`)
      .join(' · ')
  }
  if (lead.contributions) {
    return Object.entries(lead.contributions)
      .filter(([, v]) => Math.abs(v) >= 40)
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
      .slice(0, 2)
      .map(([k, v]) => `${DRIVER_LABEL[k] ?? k} ${v >= 0 ? '▲' : '▼'}`)
      .join(' · ') || '—'
  }
  return '—'
}

export default function Screener() {
  const meta = useAsync(() => api.meta(), [])
  const sectors = useAsync(() => api.sectors(), [])
  const [filters, setFilters] = useState<LeadFilters>({ direction: 'all', min_score: 0 })
  const [selected, setSelected] = useState<string | null>(null)

  const key = JSON.stringify(filters)
  const leads = useAsync(() => api.leads(filters), [key])

  const rows = leads.data?.leads ?? []
  const sel = useMemo(() => rows.find((r) => r.ticker === selected) ?? rows[0], [rows, selected])

  return (
    <div>
      <PageHeader title="Screener" subtitle={leads.data ? `Screened as of ${leads.data.as_of}` : 'Professional leads screener'}>
        {meta.data?.survivorship_biased && <Badge tone="amber">⚠ survivorship-biased</Badge>}
        <Badge tone={meta.data?.vendor === 'eodhd' ? 'green' : 'gray'}>{meta.data?.vendor ?? '…'}</Badge>
      </PageHeader>

      <FilterBar
        filters={filters}
        sectors={sectors.data ?? []}
        matchCount={leads.data?.match_count ?? 0}
        totalMatches={leads.data?.total_matches}
        onChange={setFilters}
        onReset={() => setFilters({ direction: 'all', min_score: 0 })}
      />

      {leads.loading && <Spinner label="Screening…" />}
      {leads.error && <ErrorBanner message={leads.error} />}

      {leads.data && (rows.length === 0 ? (
        <Empty message="No leads match these filters. Loosen the criteria." />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.6fr_1fr]">
          <Card className="overflow-hidden">
            <div className="max-h-[70vh] overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-white">
                  <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-400">
                    <th className="px-3 py-3 font-medium">#</th>
                    <th className="px-3 py-3 font-medium">Ticker</th>
                    <th className="px-3 py-3 font-medium">Sector</th>
                    <th className="px-3 py-3 text-right font-medium">Mkt Cap</th>
                    <th className="px-3 py-3 font-medium">Dir</th>
                    <th className="px-3 py-3 text-right font-medium">Score</th>
                    <th className="px-3 py-3 text-right font-medium">Price</th>
                    <th className="px-3 py-3 font-medium">Drivers</th>
                    <th className="px-3 py-3 text-right font-medium">Recent</th>
                    <th className="px-3 py-3 text-right font-medium">Stop</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => {
                    const active = r.ticker === sel?.ticker
                    return (
                      <tr key={r.ticker} onClick={() => setSelected(r.ticker)}
                        className={`cursor-pointer border-b border-gray-50 transition-colors ${active ? 'bg-indigo-50' : 'hover:bg-gray-50'}`}>
                        <td className="tnum px-3 py-2.5 text-gray-400">{i + 1}</td>
                        <td className="px-3 py-2.5">
                          <div className="font-semibold text-gray-900">{r.ticker}</div>
                          <div className="max-w-[160px] truncate text-xs text-gray-400">{r.name}</div>
                        </td>
                        <td className="px-3 py-2.5 text-xs text-gray-500">{r.sector || '—'}</td>
                        <td className="tnum px-3 py-2.5 text-right text-gray-700">{mktcap(r.market_cap)}</td>
                        <td className="px-3 py-2.5"><DirectionBadge dir={r.direction} /></td>
                        <td className="tnum px-3 py-2.5 text-right font-medium text-gray-900">{r.composite_score.toFixed(2)}</td>
                        <td className="tnum px-3 py-2.5 text-right text-gray-700">{usd(r.current_price, 2)}</td>
                        <td className="px-3 py-2.5 text-xs text-gray-600">{drivers(r)}</td>
                        <td className={`tnum px-3 py-2.5 text-right ${(r.recent_return ?? 0) >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                          {signedPct(r.recent_return ?? 0)}
                        </td>
                        <td className="tnum px-3 py-2.5 text-right text-gray-700">{r.stop != null ? usd(r.stop, 2) : '—'}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Card>
          {sel && <SecurityCard lead={sel} />}
        </div>
      ))}
    </div>
  )
}
