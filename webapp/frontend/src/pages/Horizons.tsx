import { useState } from 'react'
import { Opportunities } from '../components/Opportunities'
import { Link } from 'react-router-dom'
import {
  api, type LabUniverse, type PlaybookBucket, type PlaybookLead, type Tier, type TrackRow, type TrackTable,
} from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd } from '../lib/format'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'
import DailyBook from '../components/DailyBook'
import Briefing from '../components/Briefing'

type Side = 'long' | 'short'
type View = 'ranked' | 'briefing' | 'ideas' | 'book'

const UNIVERSES: { id: LabUniverse; label: string }[] = [
  { id: 'all', label: 'All stocks' },
  { id: 'large', label: 'Large caps ($2B+)' },
]

const TIER_TONE: Record<Tier, 'green' | 'amber' | 'gray'> = { High: 'green', Medium: 'amber', Low: 'gray' }
const KIND_TONE: Record<string, 'indigo' | 'gray' | 'amber'> = { tested: 'indigo', setup: 'gray', screen: 'amber' }
const KIND_HINT: Record<string, string> = {
  tested: 'The signal put stocks in the right order over 13 years, before costs; this plan itself was not tested',
  setup: 'Original setup engine — live record shown',
  screen: 'Rule-based screen, no record yet',
}
const UNPROVEN_HINT = 'No buy signal put stocks in the right order over 13 years at this holding period'
const PARTS: { key: 'evidence' | 'strength' | 'agreement' | 'conflicts' | 'fit'; label: string; max: number }[] = [
  { key: 'evidence', label: 'Evidence', max: 30 },
  { key: 'strength', label: 'Strength', max: 25 },
  { key: 'agreement', label: 'Agreement', max: 20 },
  { key: 'conflicts', label: 'Conflicts', max: 15 },
  { key: 'fit', label: 'Fit', max: 10 },
]
const DAY_TRADE = new Set([0, 1])

function ordinal(p: number): string {
  const n = Math.round(p)
  const v = n % 100
  const suf = v >= 11 && v <= 13 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n % 10] ?? 'th'
  return `${n}${suf}`
}

function pct(x: number | null | undefined, digits = 1): string {
  return x == null ? '—' : `${x >= 0 ? '+' : ''}${(x * 100).toFixed(digits)}%`
}

// record_days: a number, null = each idea's own holding period, missing = built before it was recorded
function recordPeriod(lead: PlaybookLead): string {
  if (lead.record_days === undefined) return ''
  return lead.record_days ? ` after ${lead.record_days} trading days` : ' over the holding period'
}

function Parts({ parts }: { parts: PlaybookLead['conviction_parts'] }) {
  return (
    <div className="mt-3 grid grid-cols-5 gap-1.5">
      {PARTS.filter((p) => parts[p.key] !== undefined).map((p) => {
        const v = parts[p.key] ?? 0
        const neg = p.key === 'conflicts'
        const w = Math.min(100, (Math.abs(v) / p.max) * 100)
        return (
          <div key={p.key} title={`${p.label}: ${v} of ${neg ? '-' : ''}${p.max}`}>
            <div className="h-1 overflow-hidden rounded-full bg-gray-100">
              <div className={neg ? 'h-1 bg-red-400' : 'h-1 bg-indigo-400'} style={{ width: `${w}%` }} />
            </div>
            <div className="mt-0.5 text-[10px] text-gray-400">
              {p.label} {neg && v < 0 ? v : neg ? '0' : v}
            </div>
          </div>
        )
      })}
    </div>
  )
}

function LeadCard({ lead }: { lead: PlaybookLead }) {
  const risk = Math.abs(lead.entry - lead.stop)
  const reward = Math.abs(lead.target - lead.entry)
  const total = risk + reward
  const riskPct = total > 0 ? (risk / total) * 100 : 50
  const short = lead.side === 'short'

  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-base font-semibold text-gray-900">{lead.ticker}</span>
            <Badge tone={short ? 'red' : 'green'}>{lead.side}</Badge>
            <span title={lead.unproven ? UNPROVEN_HINT : KIND_HINT[lead.kind]}><Badge tone={lead.unproven ? 'amber' : KIND_TONE[lead.kind] ?? 'gray'}>{lead.kind_label}</Badge></span>
          </div>
          <div className="mt-0.5 truncate text-xs text-gray-500">
            {lead.setup.replace(/_/g, ' ')}
            {lead.sector ? ` · ${lead.sector}` : ''}
            {lead.market_cap ? ` · $${(lead.market_cap / 1e9).toFixed(1)}B` : ''}
          </div>
        </div>
        <div className="text-right">
          <div className="text-xs text-gray-400">conviction</div>
          <div className="flex items-center justify-end gap-1.5">
            <span className="text-lg font-semibold text-gray-900">{lead.conviction}</span>
            <Badge tone={TIER_TONE[lead.tier]}>{lead.tier}</Badge>
          </div>
        </div>
      </div>

      <Parts parts={lead.conviction_parts} />
      {lead.kind === 'tested' && !short && (lead.conviction_parts.version ?? 1) >= 2 && (
        <div className="mt-1 text-[11px] text-gray-400">Tested buys get the same strength: their order in the list has not mattered over 13 years.</div>
      )}
      {(lead.conviction_parts.notes ?? []).map((n) => (
        <div key={n} className="mt-1.5 text-[11px] font-medium text-amber-700">Note: {n}</div>
      ))}

      <div className="mt-3 grid grid-cols-3 gap-2 text-sm">
        <div>
          <div className="text-xs text-gray-400">Entry</div>
          <div className="font-medium text-gray-900">{usd(lead.entry, 2)}</div>
        </div>
        <div>
          <div className="text-xs text-gray-400">Stop</div>
          <div className="font-medium text-red-600">{usd(lead.stop, 2)} <span className="text-xs text-gray-400">{pct(lead.stop / lead.entry - 1)}</span></div>
        </div>
        <div>
          <div className="text-xs text-gray-400">Target</div>
          <div className="font-medium text-green-700">{usd(lead.target, 2)} <span className="text-xs text-gray-400">{pct(lead.target / lead.entry - 1)}</span></div>
        </div>
      </div>
      <div className="mt-3 flex h-1.5 overflow-hidden rounded-full bg-gray-100">
        <div className="bg-red-400" style={{ width: `${riskPct}%` }} />
        <div className="bg-green-500" style={{ width: `${100 - riskPct}%` }} />
      </div>
      <div className="mt-1 flex justify-between text-[11px] text-gray-400">
        <span>R:R {lead.rr?.toFixed(2) ?? '—'}</span>
        <span>{lead.hold_bars != null ? `holds ~${lead.hold_bars} days` : lead.horizon_label ?? ''}</span>
      </div>

      <div className="mt-2 text-[11px] text-gray-500">
        {lead.record_n >= 30
          ? <>Live record of this book: <span className={(lead.record_mean ?? 0) >= 0 ? 'text-emerald-700' : 'text-red-600'}>{pct(lead.record_mean)}</span> vs S&amp;P{recordPeriod(lead)}, {lead.record_n} ideas</>
          : <>Live record: not enough history yet ({lead.record_n} ideas)</>}
      </div>

      {(lead.signals.length > 0 || lead.disagree.length > 0) && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {lead.signals.map((s) => (
            <span key={s.signal} className="rounded bg-gray-100 px-1.5 py-0.5 text-[11px] text-gray-600">
              {s.signal} {ordinal(short ? 100 - s.percentile * 100 : s.percentile * 100)}
              {short ? ' short rank' : ''}
            </span>
          ))}
          {lead.disagree.length > 0 && (
            <Badge tone="amber">horizons disagree: {lead.disagree.join(', ')}</Badge>
          )}
        </div>
      )}
      {lead.rationale && lead.signals.length === 0 && (
        <div className="mt-2 text-xs leading-relaxed text-gray-500">{lead.rationale}</div>
      )}
    </Card>
  )
}

function TrackRecord() {
  const { data, loading, error } = useAsync(() => api.playbookTrack(), [])
  if (loading || error || !data) return null
  return (
    <>
      <TrackCard title="Conviction track record" data={data} />
      {data.earlier && <TrackCard title={`Earlier score, ideas up to ${data.earlier.last}`} data={data.earlier} />}
    </>
  )
}

function TrackCard({ title, data }: { title: string; data: TrackTable }) {
  const cell = (r: TrackRow, h: '1d' | '3d' | '5d' | '10d') => {
    const v = r[h]
    if (v == null) return <span className="text-gray-300">—</span>
    const beat = r[`${h}_beat` as const]
    return (
      <span className={v >= 0 ? 'text-emerald-700' : 'text-red-600'}>
        {pct(v, 2)} <span className="text-gray-400">{beat != null ? `${Math.round(beat * 100)}%` : ''}</span>
      </span>
    )
  }
  return (
    <Card className="mb-5 p-4">
      <div className="flex items-baseline justify-between">
        <div className="text-sm font-semibold text-gray-800">{title}</div>
        <div className="text-xs text-gray-400">
          {data.scored} scored ideas{data.first ? ` since ${data.first}` : ''} · return vs S&amp;P 500 · % that beat it
        </div>
      </div>
      {data.rows.length === 0 ? (
        <div className="mt-2 text-xs text-gray-500">
          The score was simplified. Results for ideas scored the new way appear after their first trading day.
        </div>
      ) : (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-gray-400">
              <tr>
                <th className="py-1 text-left font-medium">Tier</th>
                <th className="text-left font-medium">Side</th>
                <th className="text-right font-medium">Ideas</th>
                {['1 day', '3 days', '5 days', '10 days'].map((h) => <th key={h} className="text-right font-medium">{h}</th>)}
                <th className="text-right font-medium">Planned exit</th>
                <th className="text-right font-medium">Closed win%</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r) => (
                <tr key={`${r.tier}-${r.direction}`} className="border-t border-gray-100">
                  <td className="py-1"><Badge tone={TIER_TONE[r.tier]}>{r.tier}</Badge></td>
                  <td className="capitalize text-gray-600">{r.direction}</td>
                  <td className="text-right text-gray-600">{r.n}</td>
                  <td className="text-right">{cell(r, '1d')}</td>
                  <td className="text-right">{cell(r, '3d')}</td>
                  <td className="text-right">{cell(r, '5d')}</td>
                  <td className="text-right">{cell(r, '10d')}</td>
                  <td className="text-right">{r.hold != null ? <span className={r.hold >= 0 ? 'text-emerald-700' : 'text-red-600'}>{pct(r.hold, 2)}</span> : <span className="text-gray-300">—</span>}</td>
                  <td className="text-right text-gray-600">{r.win_rate != null ? `${Math.round(r.win_rate * 100)}% of ${r.closed}` : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

export default function Horizons() {
  const [view, setView] = useState<View>('ranked')
  const [side, setSide] = useState<Side>('long')
  const [universe, setUniverse] = useState<LabUniverse>('all')
  const [picked, setPicked] = useState<number | null>(null)

  const longB = useAsync(() => api.playbookBuckets('long', universe), [universe])
  const shortB = useAsync(() => api.playbookBuckets('short', universe), [universe])
  const sideB = side === 'short' ? shortB : longB
  // Ignore the previous universe's buckets while the new ones load.
  const buckets: PlaybookBucket[] = sideB.loading ? [] : sideB.data?.buckets ?? []
  const count = (b: { data: { buckets: PlaybookBucket[] } | null; loading: boolean }) =>
    b.data && !b.loading ? b.data.buckets.reduce((n, x) => n + x.lead_count, 0) : null

  // null = every holding period on this side, sorted by conviction
  const bucket = picked
  const dayTrade = bucket != null && DAY_TRADE.has(bucket)
  const { data, loading, error } = useAsync(
    () => api.playbook({ side, universe, top_n: 60, ...(bucket != null ? { bucket } : {}) }),
    [bucket, side, universe])

  const switchSide = (s: Side) => { setSide(s); setPicked(null) }
  const switchUniverse = (u: LabUniverse) => { setUniverse(u); setPicked(null) }

  return (
    <div>
      <PageHeader
        title="All ideas"
        subtitle="Long and short ideas for every trading style, sorted by conviction"
      />

      <div className="mb-4 flex gap-1 border-b border-gray-200">
        {([['ranked', 'Ranked opportunities'], ['ideas', 'Ideas by style'], ['briefing', 'Pre-market'], ['book', 'Daily Book']] as [View, string][]).map(([v, label]) => (
          <button
            key={v}
            onClick={() => setView(v)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium transition ${
              v === view ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-gray-500 hover:text-gray-800'
            }`}
          >
            {label}
            {v === 'book' && <span className="ml-1.5 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700">probation</span>}
          </button>
        ))}
      </div>

      {view === 'ranked' ? <Opportunities /> : view === 'briefing' ? <Briefing /> : view === 'book' ? <DailyBook /> : (<>
      <TrackRecord />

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
        {(['long', 'short'] as Side[]).map((s) => {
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

      <div className="mb-4 flex flex-wrap gap-2">
        <button
          onClick={() => setPicked(null)}
          className={`rounded-lg border px-3 py-2 text-left text-xs transition ${
            bucket == null ? 'border-indigo-500 bg-indigo-50' : 'border-gray-200 bg-white hover:border-gray-300'
          }`}
        >
          <div className={`font-semibold ${bucket == null ? 'text-indigo-700' : 'text-gray-800'}`}>All styles</div>
          <div className="text-gray-400">by conviction</div>
          <div className="mt-0.5 text-gray-500">{count(sideB) ?? '…'} ideas</div>
        </button>
        {buckets.map((b) => {
          const on = b.id === bucket
          const live = DAY_TRADE.has(b.id)
          const none = !live && b.lead_count === 0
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
                {b.unproven && <span className="mr-1 rounded bg-amber-50 px-1 font-medium text-amber-700">unproven</span>}
                {live ? 'Live page' : none ? 'no ideas' : `${b.lead_count} ideas${b.high ? ` · ${b.high} high` : ''}`}
              </div>
            </button>
          )
        })}
      </div>

      {!sideB.loading && buckets.find((b) => b.id === bucket)?.unproven && (
        <div role="note" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
          <span className="font-semibold">Unproven ideas. </span>
          {UNPROVEN_HINT}. Each card shows this list&apos;s live record against the S&amp;P.
        </div>
      )}

      {dayTrade ? (
        <Card className="mb-5 px-4 py-3 text-sm text-gray-600">
          <div className="font-medium text-gray-800">Day trading runs on the Live page</div>
          <div className="mt-1">
            Intraday signals (opening-range breakout, VWAP momentum, volume surge, level cross)
            stream there during market hours. <Link to="/live" className="text-indigo-600 hover:underline">Open Live</Link>
          </div>
        </Card>
      ) : (
        <>
          {loading && <Spinner />}
          {(error || sideB.error) && <ErrorBanner message={String(error || sideB.error)} />}
          {data && !loading && (
            <>
              {data.leads.length === 0 ? (
                <Empty message={`No ${side} ideas${bucket != null ? ' for this holding period' : ''} in the latest session.`} />
              ) : (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                  {data.leads.map((l) => <LeadCard key={`${l.source}-${l.bucket}-${l.ticker}`} lead={l} />)}
                </div>
              )}
              <div className="mt-4 text-xs text-gray-400">
                as of {data.as_of ?? '—'} · showing {data.leads.length} of {data.total} · Signal tested = the signal ordered stocks in the lab before costs, the plan was not tested ·
                Setup = original engine · Screen = rule-based, no record yet
              </div>
            </>
          )}
        </>
      )}
      </>)}
    </div>
  )
}
