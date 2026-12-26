import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, type ResearchReport } from '../lib/api'
import { usd, num } from '../lib/format'
import { Card, PageHeader, Badge, Button, Spinner, ErrorBanner, Empty } from '../components/ui'

const pct = (v: number | null | undefined, d = 1) =>
  v == null ? '—' : `${(v * 100).toFixed(d)}%`

/** A gate row: the threshold, the actual value, and whether it cleared. */
function Gate({ g }: { g: ResearchReport['setups'][0]['gates'][0] }) {
  const tone = g.passes === null ? 'text-gray-400'
    : g.passes ? 'text-green-700' : 'text-red-600'
  return (
    <tr className="border-b border-gray-50 last:border-0">
      <td className="py-1 pr-3 font-mono text-[11px] text-gray-500">{g.metric}</td>
      <td className="py-1 pr-3 text-gray-500">{g.op} {g.threshold}</td>
      <td className={`py-1 pr-3 font-medium ${tone}`}>
        {g.value == null ? 'n/a' : Number(g.value).toFixed(3)}
      </td>
      <td className={`py-1 text-[11px] font-semibold ${tone}`}>
        {g.passes === null ? '—' : g.passes ? 'PASS' : 'FAIL'}
      </td>
    </tr>
  )
}

export default function Research() {
  const asked = useSearchParams()[0].get('ticker') ?? ''
  const [input, setInput] = useState(asked)
  const [report, setReport] = useState<ResearchReport | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Fetched ONLY on submit. Nothing is precomputed and no report is journaled —
  // asking about a ticker must not turn it into a lead.
  async function run(e?: React.FormEvent) {
    e?.preventDefault()
    const t = input.trim().toUpperCase()
    if (!t) return
    setLoading(true); setError(null)
    try {
      setReport(await api.research(t))
    } catch (err) {
      setError(String(err)); setReport(null)
    } finally {
      setLoading(false)
    }
  }

  // A ticker link from another page is a request for that report.
  useEffect(() => { if (asked) void run() }, [])   // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div>
      <PageHeader
        title="Research"
        subtitle="Ask about any symbol — what the system sees, and why it is or is not a lead"
      />

      <form onSubmit={run} className="mb-6 flex gap-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ticker, e.g. NVDA"
          className="w-48 rounded-lg border border-gray-300 px-3 py-2 text-sm uppercase focus:border-indigo-500 focus:outline-none"
        />
        <Button onClick={() => run()}>Research</Button>
      </form>

      {loading && <Spinner label="Analysing…" />}
      {error && <ErrorBanner message={error} />}
      {!report && !loading && !error && (
        <Empty message="Enter a ticker to generate a report. Nothing runs until you ask." />
      )}

      {report && !report.in_universe && (
        <Card className="px-4 py-3">
          <div className="text-sm font-semibold text-gray-900">{report.ticker}</div>
          <div className="mt-1 text-xs text-amber-800">{report.reason}</div>
        </Card>
      )}

      {report && report.in_universe && (
        <div className="space-y-6">
          {/* headline */}
          <Card className="p-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-lg font-semibold text-gray-900">{report.ticker}</span>
              <Badge tone={report.is_lead ? 'green' : 'gray'}>
                {report.is_lead ? 'IS A LEAD TODAY' : 'not a lead today'}
              </Badge>
              {report.regime && <Badge tone="indigo">regime {report.regime}</Badge>}
              <span className="text-xs text-gray-400">as of {report.as_of}</span>
            </div>
            <div className="mt-2 grid grid-cols-2 gap-x-6 gap-y-1 text-xs text-gray-600 sm:grid-cols-4">
              <div>close <span className="font-medium text-gray-900">{usd(report.profile.close ?? 0, 2)}</span></div>
              <div>sector <span className="font-medium text-gray-900">{report.profile.sector ?? '—'}</span></div>
              <div>ATR <span className="font-medium text-gray-900">{pct(report.profile.atr_pct, 2)}</span></div>
              <div>$vol/day <span className="font-medium text-gray-900">{usd(report.profile.dollar_volume ?? 0, 0)}</span></div>
              <div>mkt cap <span className="font-medium text-gray-900">{usd(report.profile.market_cap ?? 0, 0)}</span></div>
              <div>ADR <span className="font-medium text-gray-900">{pct(report.profile.adr_pct, 2)}</span></div>
              <div>gaps &gt;1% <span className="font-medium text-gray-900">{pct(report.profile.gap_rate, 0)}</span> of days</div>
              <div>gap continues <span className="font-medium text-gray-900">{pct(report.profile.gap_continuation, 0)}</span></div>
            </div>
          </Card>

          {/* trade levels, when it is a lead */}
          {report.leads.length > 0 && (
            <div>
              <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
                Trade levels
              </h2>
              <div className="space-y-3">
                {report.leads.map((l) => (
                  <Card key={`${l.bucket}-${l.setup}`} className="p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="indigo">{l.horizon_label}</Badge>
                      <span className="text-sm font-medium text-gray-800">
                        {l.setup?.replace(/_/g, ' ')}
                      </span>
                      <Badge tone={(l.rr ?? 0) >= 2 ? 'green' : 'amber'}>
                        R:R {l.rr?.toFixed(2) ?? '—'}
                      </Badge>
                    </div>
                    <div className="mt-2 grid grid-cols-3 gap-2 text-sm">
                      <div><div className="text-xs text-gray-400">Entry</div>
                        <div className="font-medium">{usd(l.entry ?? 0, 2)}</div></div>
                      <div><div className="text-xs text-gray-400">Stop</div>
                        <div className="font-medium text-red-600">{usd(l.stop ?? 0, 2)}</div></div>
                      <div><div className="text-xs text-gray-400">Target</div>
                        <div className="font-medium text-green-700">{usd(l.target ?? 0, 2)}</div></div>
                    </div>
                    <div className="mt-2 text-xs text-gray-500">{l.rationale}</div>
                  </Card>
                ))}
              </div>
            </div>
          )}

          {/* trading zones — where you would actually act */}
          {report.zones && (
            <div>
              <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
                Trading zones
              </h2>
              <Card className="p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={
                    report.zones.posture === 'buy the zone' ? 'green'
                      : report.zones.posture === 'wait for pullback' ? 'amber' : 'red'}>
                    {report.zones.posture}
                  </Badge>
                  <span className="text-xs text-gray-600">
                    mid-zone entry {usd(report.zones.entry_mid, 2)} · risk{' '}
                    <span className={report.zones.risk_pct > 0.15 ? 'font-medium text-amber-700' : ''}>
                      {pct(report.zones.risk_pct, 1)}
                    </span>
                    {report.zones.rr_t1 != null && <> · R:R {report.zones.rr_t1.toFixed(2)}</>}
                    {report.zones.rr_t2 != null && <> / {report.zones.rr_t2.toFixed(2)}</>}
                  </span>
                </div>

                <div className="mt-3 space-y-1.5">
                  {report.zones.zones.map((z, i) => {
                    const tone = z.kind === 'buy' ? 'bg-indigo-50 text-indigo-900'
                      : z.kind === 'stop' ? 'bg-red-50 text-red-900'
                      : 'bg-green-50 text-green-900'
                    const range = Math.abs(z.high - z.low) < 0.005
                      ? usd(z.low, 2)
                      : `${usd(z.low, 2)} – ${usd(z.high, 2)}`
                    return (
                      <div key={i} className={`flex flex-wrap items-baseline gap-2 rounded-md px-3 py-2 ${tone}`}>
                        <span className="w-14 text-[11px] font-semibold uppercase">{z.kind}</span>
                        <span className="font-mono text-sm font-medium">{range}</span>
                        <span className="text-xs opacity-75">{z.anchor}</span>
                        {z.note && <span className="text-[11px] opacity-60">— {z.note}</span>}
                      </div>
                    )
                  })}
                </div>

                {report.zones.warnings.length > 0 && (
                  <ul className="mt-3 space-y-1">
                    {report.zones.warnings.map((w) => (
                      <li key={w} className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">{w}</li>
                    ))}
                  </ul>
                )}

                <div className="mt-3 text-[11px] leading-relaxed text-gray-400">
                  Zones, not points — nobody fills a position at one price. The buy zone
                  spans the nearest support up to spot; the stop sits half an ATR below
                  that support so ordinary noise does not trigger it. Levels within one
                  ATR of spot are excluded: yesterday's high is where the stock trades
                  tomorrow, not resistance.
                </div>
              </Card>
            </div>
          )}

          {/* potential levels — shown whether or not anything matched */}
          {report.levels.length > 0 && (
            <div>
              <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
                Potential trading levels
              </h2>
              <Card className="p-4">
                {!report.is_lead && (
                  <div className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
                    <span className="font-semibold">No setup matched this name.</span>{' '}
                    These are where a stop and target would sit if you took the trade —
                    derived from structure and volatility, not a recommendation.
                  </div>
                )}
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-gray-200 text-left text-gray-500">
                        <th className="py-1.5 pr-3 font-medium">horizon</th>
                        <th className="py-1.5 pr-3 font-medium">entry</th>
                        <th className="py-1.5 pr-3 font-medium">stop</th>
                        <th className="py-1.5 pr-3 font-medium">target</th>
                        <th className="py-1.5 pr-3 font-medium">R:R</th>
                        <th className="py-1.5 pr-3 font-medium">risk</th>
                        <th className="py-1.5 font-medium">from</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.levels.map((l) => (
                        <tr key={l.bucket} className="border-b border-gray-50 last:border-0">
                          <td className="py-1.5 pr-3 text-gray-700">{l.horizon}</td>
                          <td className="py-1.5 pr-3 font-medium">{usd(l.entry, 2)}</td>
                          <td className="py-1.5 pr-3 font-medium text-red-600">{usd(l.stop, 2)}</td>
                          <td className="py-1.5 pr-3 font-medium text-green-700">{usd(l.target, 2)}</td>
                          <td className={`py-1.5 pr-3 font-medium ${
                            (l.rr ?? 0) >= 2 ? 'text-green-700'
                              : (l.rr ?? 0) < 1 ? 'text-red-600' : 'text-gray-700'}`}>
                            {l.rr?.toFixed(2) ?? '—'}
                          </td>
                          <td className={`py-1.5 pr-3 ${
                            l.risk_pct > 0.15 ? 'text-amber-700 font-medium' : 'text-gray-600'}`}>
                            {pct(l.risk_pct, 1)}
                          </td>
                          <td className="py-1.5 text-[11px] text-gray-400">
                            {l.stop_basis === 'swing_low' ? 'swing low' : 'ATR band'}
                            {' / '}
                            {l.target_basis === 'resistance' ? '20d high' : 'horizon cap'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {report.levels.some((l) => l.warning) && (
                  <ul className="mt-3 space-y-1">
                    {report.levels.filter((l) => l.warning).map((l) => (
                      <li key={l.bucket} className="text-xs text-amber-800">
                        <span className="font-medium">{l.horizon}:</span> {l.warning}
                      </li>
                    ))}
                  </ul>
                )}
                <div className="mt-3 text-[11px] leading-relaxed text-gray-400">
                  Stop is the tighter of the horizon's ATR band and the 10-day swing low;
                  short horizons prefer structure, long ones need the wider band. Target is
                  capped at what the horizon can travel (ATR × √bars) and pulled in to the
                  20-day high when that sits nearer. Risk % is shown because R:R alone hides
                  it — 2.5 R:R on a 20% stop is not the same trade as 2.5 R:R on a 3% stop.
                </div>
              </Card>
            </div>
          )}

          {/* setups, gate by gate */}
          <div>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
              Setups — every gate, with this name's actual value
            </h2>
            <div className="space-y-3">
              {report.setups.map((s) => (
                <Card key={`${s.bucket}-${s.setup}`} className="p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={s.matched ? 'green' : 'gray'}>
                      {s.matched ? 'MATCH' : 'no match'}
                    </Badge>
                    <span className="text-sm font-medium text-gray-800">
                      {s.setup.replace(/_/g, ' ')}
                    </span>
                    <span className="text-xs text-gray-400">{s.horizon}</span>
                    {!s.matched && s.first_failure && (
                      <span className="text-xs text-red-600">
                        {s.failed_count} gate{s.failed_count === 1 ? '' : 's'} failed
                        {' '}· first: {s.first_failure}
                      </span>
                    )}
                  </div>
                  <table className="mt-2 w-full text-xs">
                    <tbody>{s.gates.map((g) => <Gate key={g.gate} g={g} />)}</tbody>
                  </table>
                </Card>
              ))}
            </div>
          </div>

          {/* composite ranks */}
          <div>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
              Composite models — where it ranks
            </h2>
            <div className="space-y-3">
              {report.composites.map((c) => (
                <Card key={c.bucket} className="p-4">
                  {!c.ranked ? (
                    <div className="text-xs text-gray-500">
                      <span className="font-medium text-gray-800">{c.name}</span> — {c.reason}
                    </div>
                  ) : (
                    <>
                      <div className="flex flex-wrap items-baseline gap-2">
                        <span className="text-sm font-medium text-gray-800">{c.name}</span>
                        <span className="text-xs text-gray-400">{c.horizon}</span>
                        <Badge tone={(c.percentile ?? 0) > 0.8 ? 'green'
                          : (c.percentile ?? 0) < 0.2 ? 'red' : 'gray'}>
                          rank {num(c.rank ?? 0)} of {num(c.universe ?? 0)}
                        </Badge>
                        <span className="text-xs text-gray-500">
                          score {c.score?.toFixed(3)} · confidence {c.confidence?.toFixed(0)}
                          {' '}· coverage {pct(c.coverage, 0)}
                        </span>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {c.top_factors?.map((f) => (
                          <span key={f.factor}
                            className={`rounded px-1.5 py-0.5 text-[11px] ${
                              (f.value ?? 0) > 0 ? 'bg-green-50 text-green-800'
                                                 : 'bg-red-50 text-red-800'}`}>
                            {f.factor} {(f.value ?? 0) > 0 ? '+' : ''}{f.value?.toFixed(2)}
                          </span>
                        ))}
                      </div>
                    </>
                  )}
                </Card>
              ))}
            </div>
          </div>

          {/* ledger evidence */}
          <div>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
              How these setups have actually performed
            </h2>
            <Card className="p-4">
              {!report.evidence.available ? (
                <div className="text-xs text-gray-500">{report.evidence.note}</div>
              ) : (
                <>
                  <table className="w-full text-xs">
                    <thead><tr className="border-b border-gray-200 text-left text-gray-500">
                      <th className="py-1 font-medium">setup</th>
                      <th className="py-1 font-medium">closed</th>
                      <th className="py-1 font-medium">open</th>
                      <th className="py-1 font-medium">hit rate</th>
                      <th className="py-1 font-medium">mean R</th>
                    </tr></thead>
                    <tbody>
                      {report.evidence.setups?.map((s) => (
                        <tr key={s.setup} className="border-b border-gray-50">
                          <td className="py-1">{s.setup?.replace(/_/g, ' ')}</td>
                          <td className="py-1">{s.closed}</td>
                          <td className="py-1 text-gray-400">{s.still_open}</td>
                          <td className="py-1">{pct(s.hit_rate, 0)}</td>
                          <td className={`py-1 font-medium ${(s.expectancy_R ?? 0) > 0 ? 'text-green-700' : 'text-red-600'}`}>
                            {s.expectancy_R == null ? '—' : (s.expectancy_R > 0 ? '+' : '') + s.expectancy_R.toFixed(3)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {report.evidence.setups?.some((s) => s.caveat) && (
                    <div className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
                      Some rows have fewer than 30 closed trades — a number, not evidence.
                    </div>
                  )}
                  <div className="mt-2 text-[11px] text-gray-400">{report.evidence.note}</div>
                </>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  )
}
