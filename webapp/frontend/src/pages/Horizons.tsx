import { useState } from 'react'
import { api, type BucketLead, type BucketInfo } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, num } from '../lib/format'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'

/** Colour the R:R so a marginal trade is visible at a glance. */
function rrTone(rr: number | null): 'green' | 'amber' | 'gray' {
  if (rr == null) return 'gray'
  if (rr >= 2.5) return 'green'
  if (rr >= 1.5) return 'amber'
  return 'gray'
}

function LeadCard({ lead }: { lead: BucketLead }) {
  const risk = lead.entry - lead.stop
  const reward = lead.target - lead.entry
  // Proportional risk/reward bar — the shape of the trade, readable without arithmetic.
  const total = risk + reward
  const riskPct = total > 0 ? (risk / total) * 100 : 50

  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-base font-semibold text-gray-900">{lead.ticker}</span>
            <Badge tone="indigo">{lead.direction}</Badge>
            <Badge tone={rrTone(lead.rr)}>R:R {lead.rr?.toFixed(2) ?? '—'}</Badge>
          </div>
          <div className="mt-0.5 text-xs text-gray-500">
            {lead.setup.replace(/_/g, ' ')}
            {lead.sector ? ` · ${lead.sector}` : ''}
          </div>
        </div>
        <div className="text-right">
          <div className="text-xs text-gray-400">strength</div>
          <div className="text-sm font-semibold text-gray-800">{(lead.strength * 100).toFixed(0)}</div>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-2 text-sm">
        <div>
          <div className="text-xs text-gray-400">Entry</div>
          <div className="font-medium text-gray-900">{usd(lead.entry, 2)}</div>
        </div>
        <div>
          <div className="text-xs text-gray-400">Stop</div>
          <div className="font-medium text-red-600">{usd(lead.stop, 2)}</div>
        </div>
        <div>
          <div className="text-xs text-gray-400">Target</div>
          <div className="font-medium text-green-700">{usd(lead.target, 2)}</div>
        </div>
      </div>

      <div className="mt-3 flex h-1.5 overflow-hidden rounded-full bg-gray-100">
        <div className="bg-red-400" style={{ width: `${riskPct}%` }} />
        <div className="bg-green-500" style={{ width: `${100 - riskPct}%` }} />
      </div>
      <div className="mt-1 flex justify-between text-[11px] text-gray-400">
        <span>risk {usd(risk, 2)}/sh · {lead.risk_atr?.toFixed(2) ?? '—'} ATR</span>
        <span>reward {usd(reward, 2)}/sh · {lead.reward_atr?.toFixed(2) ?? '—'} ATR</span>
      </div>

      {lead.shares != null ? (
        <div className="mt-3 rounded-md bg-gray-50 px-3 py-2 text-xs text-gray-600">
          <span className="font-medium text-gray-800">{num(lead.shares)} shares</span>
          {' · '}{usd(lead.position_dollars ?? 0, 0)} position
          {' · '}risking {usd(lead.risk_dollars ?? 0, 0)}
          {lead.risk_pct_of_equity != null && ` (${(lead.risk_pct_of_equity * 100).toFixed(1)}% of equity)`}
        </div>
      ) : (
        <div className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">
          Not sized — set <code className="font-mono">leads.risk.account_equity</code> in config.yaml
        </div>
      )}

      <div className="mt-3 text-xs leading-relaxed text-gray-500">{lead.rationale}</div>
    </Card>
  )
}

export default function Horizons() {
  const [bucket, setBucket] = useState<number>(3)
  const { data, loading, error } = useAsync(
    () => api.bucketLeads({ bucket, top_n: 50 }), [bucket])

  const buckets: BucketInfo[] = data?.buckets ?? []
  const active = buckets.find((b) => b.id === bucket)

  return (
    <div>
      <PageHeader
        title="Horizons"
        subtitle="Leads by holding period — each one a constructed trade, not a score"
      />

      {/* Bucket selector. Empty buckets stay visible with their reason, so the page
          never implies a horizon is unsupported when it is merely not built yet. */}
      <div className="mb-5 flex flex-wrap gap-2">
        {buckets.map((b) => {
          const on = b.id === bucket
          const has = b.lead_count > 0
          return (
            <button
              key={b.id}
              onClick={() => setBucket(b.id)}
              className={`rounded-lg border px-3 py-2 text-left text-xs transition ${
                on ? 'border-indigo-500 bg-indigo-50' : 'border-gray-200 bg-white hover:border-gray-300'
              } ${has ? '' : 'opacity-60'}`}
            >
              <div className={`font-semibold ${on ? 'text-indigo-700' : 'text-gray-800'}`}>
                {b.name.replace(/_/g, ' ')}
              </div>
              <div className="text-gray-400">{b.label}</div>
              <div className="mt-0.5 text-gray-500">
                {has ? `${b.lead_count} leads` : 'none'}
              </div>
            </button>
          )
        })}
      </div>

      {active?.note && active.lead_count === 0 && (
        <Card className="mb-5 px-4 py-3 text-sm text-gray-600">{active.note}</Card>
      )}

      {loading && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}

      {data && !loading && (
        <>
          <div className="mb-3 text-xs text-gray-400">
            as of {data.as_of ?? '—'} · {data.total} lead{data.total === 1 ? '' : 's'}
            {active && ` · ${active.method} · ${active.style}`}
          </div>
          {data.leads.length === 0 ? (
            <Empty message="No setups matched in this bucket for the latest session." />
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {data.leads.map((l) => <LeadCard key={`${l.bucket}-${l.ticker}`} lead={l} />)}
            </div>
          )}
        </>
      )}
    </div>
  )
}
