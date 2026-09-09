import { useState } from 'react'
import { api, type CohortLead, type CohortReport } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'

const SETUPS = ['', 'momentum_continuation', 'base_breakout',
                'strong_close_continuation', 'pullback_in_uptrend']

function cap(v: number | null) {
  if (v == null) return '—'
  if (v >= 1e12) return `$${(v / 1e12).toFixed(2)}T`
  if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`
  return `$${(v / 1e6).toFixed(0)}M`
}
const pct = (v: number | null, d = 0) => (v == null ? '—' : `${(v * 100).toFixed(d)}%`)
const n = (v: number | null, d = 0) => (v == null ? '—' : v.toFixed(d))

/** R:R of exactly 1.50 means the stop fell back to the horizon's ATR cap. */
function rrTone(rr: number | null) {
  if (rr == null) return 'gray'
  if (rr >= 2.5) return 'green'
  if (rr >= 1.75) return 'amber'
  return 'gray'
}

function Row({ l, highlight }: { l: CohortLead; highlight?: boolean }) {
  return (
    <tr className={highlight ? 'bg-indigo-50/60' : undefined}>
      <td className="px-2 py-1.5 font-medium text-gray-900">{l.ticker}</td>
      <td className="px-2 py-1.5 text-xs text-gray-500">{l.setup.replace(/_/g, ' ')}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">{cap(l.market_cap)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums font-medium">
        {l.strength == null ? '—' : (l.strength * 100).toFixed(0)}
      </td>
      <td className="px-2 py-1.5 text-right">
        <Badge tone={rrTone(l.rr) as never}>{l.rr?.toFixed(2) ?? '—'}</Badge>
      </td>
      <td className="px-2 py-1.5 text-right tabular-nums">{n(l.adx)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">{pct(l.rs_spy)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">{pct(l.atr_pct, 1)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">{n(l.pct_52w, 2)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">{pct(l.profit_margin)}</td>
      <td className="px-2 py-1.5 text-xs text-gray-500">{l.sector}</td>
    </tr>
  )
}

function Table({ leads, refTickers }: { leads: CohortLead[]; refTickers: Set<string> }) {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-400">
            <th className="px-2 py-1.5 text-left">Ticker</th>
            <th className="px-2 py-1.5 text-left">Setup</th>
            <th className="px-2 py-1.5 text-right">Mcap</th>
            <th className="px-2 py-1.5 text-right" title="Fit to this setup's own pattern — NOT comparable across setups">Str</th>
            <th className="px-2 py-1.5 text-right" title="1.50 means the stop hit the ATR cap">R:R</th>
            <th className="px-2 py-1.5 text-right" title="Trend strength, no direction">ADX</th>
            <th className="px-2 py-1.5 text-right">RS/SPY</th>
            <th className="px-2 py-1.5 text-right">ATR%</th>
            <th className="px-2 py-1.5 text-right" title="0 = 52-week low, 1 = high">52w</th>
            <th className="px-2 py-1.5 text-right">Margin</th>
            <th className="px-2 py-1.5 text-left">Sector</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {leads.map((l) => (
            <Row key={`${l.ticker}-${l.bucket}-${l.setup}`} l={l}
                 highlight={refTickers.has(l.ticker)} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Reports() {
  const [setup, setSetup] = useState('')
  const [reference, setReference] = useState('')
  const [applied, setApplied] = useState({ setup: '', reference: '' })
  const rep = useAsync<CohortReport>(
    () => api.cohort({
      setup: applied.setup || undefined,
      reference: applied.reference || undefined,
    }),
    [applied.setup, applied.reference],
  )

  const refSet = new Set(
    (applied.reference || '').split(',').map((s) => s.trim().toUpperCase()).filter(Boolean),
  )

  return (
    <div className="space-y-5">
      <PageHeader
        title="Reports"
        subtitle="Named, repeatable analyses you can ask for by name."
      />

      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-xs text-gray-500">Setup</label>
            <select value={setup} onChange={(e) => setSetup(e.target.value)}
                    className="mt-1 rounded border border-gray-300 px-2 py-1 text-sm">
              {SETUPS.map((s) => (
                <option key={s} value={s}>{s ? s.replace(/_/g, ' ') : 'all setups'}</option>
              ))}
            </select>
          </div>
          <div className="grow">
            <label className="block text-xs text-gray-500">
              Compare against (non-lead tickers, comma separated)
            </label>
            <input value={reference} onChange={(e) => setReference(e.target.value)}
                   placeholder="GOOG, AMZN"
                   className="mt-1 w-full rounded border border-gray-300 px-2 py-1 text-sm" />
          </div>
          <button onClick={() => setApplied({ setup, reference })}
                  className="rounded bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700">
            Run report
          </button>
        </div>
        <p className="mt-2 text-xs text-gray-500">
          Ask for this in chat as <span className="font-medium">“run the cohort report”</span>.
          Adding reference tickers never makes them leads.
        </p>
      </Card>

      {rep.loading && <Spinner />}
      {rep.error && <ErrorBanner message={String(rep.error)} />}
      {rep.data && (
        <>
          <Card className="p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-lg font-semibold text-gray-900">{rep.data.title}</h2>
              <div className="text-xs text-gray-500">
                as of {rep.data.as_of}
                {rep.data.regime ? ` · regime ${rep.data.regime}` : ''}
                {' · '}{rep.data.cohort_size} of {rep.data.total_leads} leads
              </div>
            </div>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-400">
                    <th className="px-2 py-1.5 text-left">Market cap</th>
                    {Object.keys(rep.data.distribution[0]?.by_bucket ?? {}).map((b) => (
                      <th key={b} className="px-2 py-1.5 text-right">b{b}</th>
                    ))}
                    <th className="px-2 py-1.5 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {rep.data.distribution.map((d) => (
                    <tr key={d.band}>
                      <td className="px-2 py-1.5 font-medium text-gray-700">{d.band}</td>
                      {Object.entries(d.by_bucket).map(([b, v]) => (
                        <td key={b} className="px-2 py-1.5 text-right tabular-nums text-gray-600">{v}</td>
                      ))}
                      <td className="px-2 py-1.5 text-right font-semibold tabular-nums">{d.total}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          {rep.data.reference.length > 0 && (
            <Card className="p-4">
              <h3 className="text-sm font-semibold text-gray-900">Reference names (not leads)</h3>
              <div className="mt-2 overflow-x-auto">
                <table className="min-w-full text-sm">
                  <thead>
                    <tr className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-400">
                      <th className="px-2 py-1.5 text-left">Ticker</th>
                      <th className="px-2 py-1.5 text-left">Band</th>
                      <th className="px-2 py-1.5 text-right">Mcap</th>
                      <th className="px-2 py-1.5 text-right">ADX</th>
                      <th className="px-2 py-1.5 text-right">RS/SPY</th>
                      <th className="px-2 py-1.5 text-right">ATR%</th>
                      <th className="px-2 py-1.5 text-right">52w</th>
                      <th className="px-2 py-1.5 text-right">Margin</th>
                      <th className="px-2 py-1.5 text-left">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {rep.data.reference.map((r) => (
                      <tr key={r.ticker} className="bg-indigo-50/60">
                        <td className="px-2 py-1.5 font-medium text-gray-900">{r.ticker}</td>
                        <td className="px-2 py-1.5 text-xs text-gray-500">{r.cap_band ?? '—'}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{cap(r.market_cap ?? null)}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{n(r.adx ?? null)}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{pct(r.rs_spy ?? null)}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{pct(r.atr_pct ?? null, 1)}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{n(r.pct_52w ?? null, 2)}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{pct(r.profit_margin ?? null)}</td>
                        <td className="px-2 py-1.5 text-xs">
                          {r.in_universe
                            ? (r.is_lead ? <Badge tone="green">lead</Badge> : <span className="text-gray-500">not a lead</span>)
                            : <span className="text-gray-400">not in universe</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          <Card className="p-4">
            <h3 className="text-sm font-semibold text-gray-900">Peer groups by setup</h3>
            <p className="mt-1 text-xs text-gray-500">
              Grouped by setup because strength ranks fit within one pattern and does not
              compare across them.
            </p>
            <div className="mt-3 space-y-5">
              {rep.data.peers.map((p) => (
                <div key={p.setup}>
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className="text-sm font-medium text-gray-800">
                      {p.setup.replace(/_/g, ' ')}
                    </span>
                    <span className="text-xs text-gray-500">
                      {p.count} leads · {cap(p.cap_min)}–{cap(p.cap_max)} · median R:R {p.median_rr.toFixed(2)}
                      {p.at_atr_cap > 0 && ` · ${p.at_atr_cap} at the ATR cap`}
                    </span>
                  </div>
                  <div className="mt-1">
                    <Table leads={p.leads} refTickers={refSet} />
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card className="p-4">
            <h3 className="text-sm font-semibold text-gray-900">By market-cap band</h3>
            <div className="mt-3 space-y-5">
              {rep.data.bands.map((b) => (
                <div key={b.band}>
                  <div className="text-sm font-medium text-gray-800">
                    {b.band} <span className="text-xs font-normal text-gray-500">· {b.count} leads</span>
                  </div>
                  <div className="mt-1"><Table leads={b.leads} refTickers={refSet} /></div>
                </div>
              ))}
              {rep.data.bands.length === 0 && <Empty message="No leads match that filter." />}
            </div>
          </Card>

          <Card className="p-4">
            <h3 className="text-sm font-semibold text-gray-900">How to read this</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-gray-600">
              {rep.data.notes.map((t) => <li key={t}>{t}</li>)}
            </ul>
          </Card>
        </>
      )}
    </div>
  )
}
