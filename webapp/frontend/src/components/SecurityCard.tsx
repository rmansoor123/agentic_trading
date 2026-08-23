import type { Lead } from '../lib/api'
import { usd, pct, signedPct, num, mktcap } from '../lib/format'
import { Card, DirectionBadge } from './ui'

export default function SecurityCard({ lead }: { lead: Lead }) {
  const pos = lead.week52_pos

  return (
    <Card className="sticky top-8 h-fit p-6">
      <div className="flex items-baseline justify-between">
        <div>
          <div className="text-lg font-bold text-gray-900">{lead.ticker}</div>
          <div className="text-xs text-gray-400">{lead.name}</div>
          <div className="mt-0.5 text-xs text-gray-400">
            {lead.sector || '—'}{lead.industry ? ` › ${lead.industry}` : ''}
          </div>
        </div>
        <div className="text-right">
          <DirectionBadge dir={lead.direction} />
          <div className="tnum mt-1 flex items-center gap-2 text-sm">
            <span className="font-semibold text-gray-900">score {lead.composite_score.toFixed(2)}</span>
            <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${
              lead.confidence >= 66 ? 'bg-emerald-100 text-emerald-700'
              : lead.confidence >= 33 ? 'bg-amber-100 text-amber-800'
              : 'bg-gray-100 text-gray-600'}`}>
              {lead.confidence.toFixed(0)}% confidence
            </span>
            <span className="text-gray-400">{Math.round(lead.agreement * 100)}% agree</span>
          </div>
          <div className="mt-2 flex flex-wrap gap-1">
            {lead.top_contributors.map((c) => (
              <span key={c.factor} className={`rounded px-1.5 py-0.5 text-[11px] ${
                c.value >= 0 ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                {c.factor.replace(/_/g, ' ')} {c.value >= 0 ? '+' : ''}{c.value.toFixed(2)}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Field label="Price" value={usd(lead.current_price, 2)} />
        <Field label="Market cap" value={mktcap(lead.market_cap)} />
        <Field label="Shares out" value={(lead.shares_outstanding ?? 0) > 0 ? `${num((lead.shares_outstanding ?? 0) / 1e6, 0)}M` : '—'} />
        <Field label="$ Volume" value={mktcap(lead.dollar_volume)} />
        <Field label="Recent return" value={signedPct(lead.recent_return ?? 0)} tone={(lead.recent_return ?? 0) >= 0 ? 'good' : 'bad'} />
        <Field label="Volatility (20d)" value={pct(lead.volatility_20d ?? 0)} />
      </div>

      {pos != null && lead.week52_low != null && lead.week52_high != null && (
        <div className="mt-4">
          <div className="mb-1 flex justify-between text-xs text-gray-400">
            <span>52w {usd(lead.week52_low, 0)}</span><span>{usd(lead.week52_high, 0)}</span>
          </div>
          <div className="relative h-1.5 rounded-full bg-gray-200">
            <div className="absolute top-1/2 h-3 w-3 -translate-y-1/2 rounded-full bg-indigo-600"
              style={{ left: `calc(${pos * 100}% - 6px)` }} />
          </div>
        </div>
      )}

      {lead.rationale && (
        <div className="mt-6">
          <div className="mb-2 text-xs font-medium uppercase tracking-wide text-gray-400">Why</div>
          <ul className="space-y-1 text-sm text-gray-700">
            {lead.rationale.lines.map((l, i) => (
              <li key={i} className="flex gap-2"><span className="text-gray-300">•</span>{l}</li>
            ))}
          </ul>
          <div className="mt-2 text-sm font-medium text-gray-900">▸ {lead.rationale.synthesis}</div>
        </div>
      )}

      {lead.stop != null && lead.target != null && (
        <div className="mt-5 rounded-lg bg-gray-50 p-4">
          <div className="mb-2 text-xs font-medium uppercase tracking-wide text-gray-400">Trade levels</div>
          <div className="grid grid-cols-3 gap-3 text-sm">
            <Level label="Entry" value={usd(lead.current_price, 2)} />
            <Level label="Stop" value={usd(lead.stop, 2)}
              sub={pct((lead.stop - lead.current_price) / lead.current_price)} tone="bad" />
            <Level label="Target" value={usd(lead.target, 2)}
              sub={`+${pct((lead.target - lead.current_price) / lead.current_price)} · 2R`} tone="good" />
          </div>
          <div className="tnum mt-2 text-xs text-gray-500">
            Risk/sh {usd(lead.risk_per_share ?? 0, 2)} · suggested {(lead.suggested_shares ?? 0).toLocaleString()} sh
            {' '}≈ {usd(lead.suggested_dollars ?? 0)}
          </div>
        </div>
      )}
    </Card>
  )
}

function Field({ label, value, tone = 'default' }: {
  label: string; value: string; tone?: 'default' | 'good' | 'bad'
}) {
  const cls = tone === 'good' ? 'text-emerald-600' : tone === 'bad' ? 'text-red-600' : 'text-gray-900'
  return <div><div className="text-xs text-gray-400">{label}</div><div className={`tnum mt-0.5 font-medium ${cls}`}>{value}</div></div>
}

function Level({ label, value, sub, tone = 'default' }: {
  label: string; value: string; sub?: string; tone?: 'default' | 'good' | 'bad'
}) {
  const cls = tone === 'good' ? 'text-emerald-600' : tone === 'bad' ? 'text-red-600' : 'text-gray-900'
  return (
    <div>
      <div className="text-xs text-gray-400">{label}</div>
      <div className="tnum mt-0.5 font-semibold text-gray-900">{value}</div>
      {sub && <div className={`tnum text-xs ${cls}`}>{sub}</div>}
    </div>
  )
}
