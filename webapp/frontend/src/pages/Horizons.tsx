import { useState } from 'react'
import { api, type LabLead, type LabBucketInfo, type LabUniverse } from '../lib/api'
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

function ordinal(p: number): string {
  const n = Math.round(p)
  const v = n % 100
  const suf = v >= 11 && v <= 13 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n % 10] ?? 'th'
  return `${n}${suf}`
}

type Side = 'long' | 'short'

const UNIVERSES: { id: LabUniverse; label: string }[] = [
  { id: 'all', label: 'All stocks' },
  { id: 'large', label: 'Large caps ($2B+)' },
]

function LeadCard({ lead }: { lead: LabLead }) {
  const risk = Math.abs(lead.entry - lead.stop)
  const reward = Math.abs(lead.target - lead.entry)
  // Proportional risk/reward bar — the shape of the trade, readable without arithmetic.
  const total = risk + reward
  const riskPct = total > 0 ? (risk / total) * 100 : 50

  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-base font-semibold text-gray-900">{lead.ticker}</span>
            <Badge tone={lead.direction === 'short' ? 'red' : 'green'}>{lead.direction}</Badge>
            <Badge tone={rrTone(lead.rr)}>R:R {lead.rr?.toFixed(2) ?? '—'}</Badge>
          </div>
          <div className="mt-0.5 text-xs text-gray-500">
            {lead.setup.replace(/_/g, ' ')}
            {lead.sector ? ` · ${lead.sector}` : ''}
            {lead.hold_bars != null && ` · holds ~${lead.hold_bars} days`}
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

      {(lead.signals.length > 0 || lead.disagree.length > 0) && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          {lead.signals.map((s) => (
            <span key={s.signal} className="rounded bg-gray-100 px-1.5 py-0.5 text-[11px] text-gray-600">
              {s.signal} {ordinal(lead.side === 'short' ? 100 - s.percentile * 100 : s.percentile * 100)}
              {lead.side === 'short' ? ' short rank' : ''}
            </span>
          ))}
          {lead.disagree.length > 0 && (
            <Badge tone="amber">horizons disagree: {lead.disagree.join(', ')}</Badge>
          )}
        </div>
      )}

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
  const [side, setSide] = useState<Side>('short')
  const [universe, setUniverse] = useState<LabUniverse>('all')
  const [picked, setPicked] = useState<number | null>(null)

  // Both sides' bucket summaries: drive the tab counts and the default bucket.
  const shortB = useAsync(() => api.labBuckets('short', universe), [universe])
  const longB = useAsync(() => api.labBuckets('long', universe), [universe])
  // Ignore the previous universe's buckets while the new ones load.
  const sideB = side === 'short' ? shortB : longB
  const sideBuckets: LabBucketInfo[] = sideB.loading ? [] : sideB.data?.buckets ?? []
  const count = (b: { data: { buckets: LabBucketInfo[] } | null; loading: boolean }) =>
    b.data && !b.loading ? b.data.buckets.reduce((n, x) => n + x.lead_count, 0) : null

  // Default: first bucket with live signals on this side (fallback bucket 3).
  const bucket = picked ?? sideBuckets.find((b) => b.live_signals.length > 0)?.id ?? 3

  const { data, loading, error } = useAsync(
    () => api.labLeads({ bucket, side, top_n: 50, universe }), [bucket, side, universe])

  const buckets: LabBucketInfo[] = sideBuckets.length > 0 ? sideBuckets
    : data?.side === side && data.universe === universe ? data.buckets : []
  const active = buckets.find((b) => b.id === bucket)
  const noSignal = active != null && active.live_signals.length === 0

  const switchSide = (s: Side) => { setSide(s); setPicked(null) }
  const switchUniverse = (u: LabUniverse) => { setUniverse(u); setPicked(null) }

  return (
    <div>
      <PageHeader
        title="Horizons"
        subtitle="Leads by holding period, built from the signal lab's validated signals"
      />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="mr-2 inline-flex rounded-lg border border-gray-200 bg-white p-0.5">
          {UNIVERSES.map((u) => (
            <button
              key={u.id}
              onClick={() => switchUniverse(u.id)}
              className={`rounded-md px-3 py-1 text-sm font-medium transition ${
                u.id === universe ? 'bg-indigo-600 text-white' : 'text-gray-600 hover:text-gray-900'
              }`}
            >
              {u.label}
            </button>
          ))}
        </div>
        {(['short', 'long'] as Side[]).map((s) => {
          const c = count(s === 'short' ? shortB : longB)
          const on = s === side
          return (
            <button
              key={s}
              onClick={() => switchSide(s)}
              className={`rounded-lg border px-4 py-1.5 text-sm font-medium capitalize transition ${
                on ? 'border-indigo-500 bg-indigo-50 text-indigo-700'
                   : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300'
              }`}
            >
              {s} <span className="ml-1 text-xs text-gray-400">{c ?? '…'}</span>
            </button>
          )
        })}
      </div>

      <div className="mb-3 flex flex-wrap gap-2">
        {buckets.map((b) => {
          const on = b.id === bucket
          const none = b.live_signals.length === 0
          return (
            <button
              key={b.id}
              onClick={() => setPicked(b.id)}
              className={`rounded-lg border px-3 py-2 text-left text-xs transition ${
                on ? 'border-indigo-500 bg-indigo-50' : 'border-gray-200 bg-white hover:border-gray-300'
              } ${none ? 'opacity-60' : ''}`}
            >
              <div className={`font-semibold ${on ? 'text-indigo-700' : 'text-gray-800'}`}>
                {b.name.replace(/_/g, ' ')}
              </div>
              <div className="text-gray-400">{b.label}</div>
              <div className="mt-0.5 text-gray-500">
                {none ? 'no signal' : `${b.lead_count} leads`}
              </div>
            </button>
          )
        })}
      </div>

      {active && !noSignal && (
        <div className="mb-5 text-xs text-gray-500">
          Signals:{' '}
          {active.live_signals.map((s, i) => (
            <span key={s.name}>
              {i > 0 && ' · '}
              {s.name} (t {s.t.toFixed(1)})
            </span>
          ))}
        </div>
      )}
      {active && noSignal && (
        <Card className="mb-5 px-4 py-3 text-sm text-gray-600">
          <div className="font-medium text-gray-800">{active.note || 'No validated signal yet'}</div>
          <div className="mt-1">
            The signal lab has not found a signal that passes its out-of-sample bar for this
            holding period and side{universe === 'large' ? ' among stocks worth $2B+' : ''}.
            Leads appear here automatically when one does.
          </div>
        </Card>
      )}

      {loading && <Spinner />}
      {(error || sideB.error) && <ErrorBanner message={String(error || sideB.error)} />}

      {data && !loading && (
        <>
          {data.leads.length === 0 ? (
            !noSignal && <Empty message="No leads in this bucket for the latest session." />
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {data.leads.map((l) => <LeadCard key={`${l.bucket}-${l.ticker}`} lead={l} />)}
            </div>
          )}
          <div className="mt-4 text-xs text-gray-400">
            as of {data.as_of ?? '—'} · lab {data.lab_version ?? '—'} · {data.total} lead{data.total === 1 ? '' : 's'}
            {data.results_changed && ' · lab re-run since these leads — refreshed tonight'}
          </div>
        </>
      )}
    </div>
  )
}
