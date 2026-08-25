import { useState } from 'react'
import { api, type GlossaryResponse, type GlossaryBucket } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { Card, PageHeader, Badge, Spinner, ErrorBanner } from '../components/ui'

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-8">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-gray-500">{title}</h2>
      {children}
    </div>
  )
}

/** Findings that were measured, including the unflattering ones, get their own tone. */
function Measured({ text }: { text: string }) {
  const negative = /NEGATIVE|WORSE|underperform|nothing|flat|no detectable|not yet/i.test(text)
  return (
    <div className={`mt-2 rounded-md px-3 py-2 text-xs leading-relaxed ${
      negative ? 'bg-amber-50 text-amber-900' : 'bg-green-50 text-green-900'}`}>
      <span className="font-semibold">Measured: </span>{text}
    </div>
  )
}

function BucketDetail({ b, metrics }: { b: GlossaryBucket; metrics: GlossaryResponse['metrics'] }) {
  const groups: Record<string, string[]> = {}
  for (const m of b.metrics) {
    const g = metrics[m]?.group ?? 'other'
    ;(groups[g] ??= []).push(m)
  }

  return (
    <div>
      <Card className="mb-5 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-base font-semibold text-gray-900">{b.name.replace(/_/g, ' ')}</span>
          <Badge tone="indigo">{b.label}</Badge>
          <Badge tone={b.method === 'setup' ? 'green' : 'amber'}>{b.method}</Badge>
          <Badge tone="gray">{b.engine}</Badge>
          <Badge tone="gray">style: {b.style}</Badge>
        </div>
        <div className="mt-2 text-xs text-gray-500">
          Holding window {b.min_days}–{b.max_days ?? '∞'} trading days · stop band{' '}
          {b.stop_atr[0]}–{b.stop_atr[1]} ATR
          {b.note && <> · {b.note}</>}
        </div>
      </Card>

      {b.setups.length > 0 && (
        <Section title="Setups">
          <div className="space-y-4">
            {b.setups.map((s) => (
              <Card key={s.name} className="p-4">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-gray-900">{s.name.replace(/_/g, ' ')}</span>
                  <Badge tone="indigo">{s.thesis}</Badge>
                </div>
                <p className="mt-2 text-sm text-gray-700">{s.what}</p>

                <div className="mt-3 text-xs font-semibold text-gray-500">Gates — all must pass</div>
                <ul className="mt-1 space-y-0.5">
                  {s.gates.map((g) => (
                    <li key={g} className="text-xs text-gray-600">· {g}</li>
                  ))}
                </ul>

                <div className="mt-3 text-xs font-semibold text-gray-500">Trade construction</div>
                <p className="mt-1 text-xs text-gray-600">{s.construction}</p>

                <Measured text={s.calibration} />

                <div className="mt-3 text-xs font-semibold text-gray-500">How to refine it</div>
                <ul className="mt-1 space-y-0.5">
                  {s.refine.map((r) => (
                    <li key={r} className="text-xs text-gray-600">→ {r}</li>
                  ))}
                </ul>
              </Card>
            ))}
          </div>
        </Section>
      )}

      {b.model && (
        <Section title="Composite model">
          <Card className="p-4">
            <p className="text-sm text-gray-700">
              This bucket ranks the universe rather than matching a pattern. Factors are
              rank-normalised, averaged within category, then weighted across categories.
            </p>
            <div className="mt-3 space-y-2">
              {b.model.categories.map((c) => (
                <div key={c.name} className="rounded-md border border-gray-100 px-3 py-2">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-gray-800">{c.name}</span>
                    <Badge tone="gray">weight {c.weight}</Badge>
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {c.factors.map((f) => (
                      <span key={f.metric}
                        className={`rounded px-1.5 py-0.5 text-[11px] ${
                          f.orientation > 0 ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'}`}>
                        {f.metric} {f.orientation > 0 ? '↑' : '↓'}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-2 text-[11px] text-gray-400">
              ↑ higher is better · ↓ lower is better
            </div>
          </Card>
        </Section>
      )}

      <Section title={`Metrics used (${b.metrics.length})`}>
        <div className="space-y-4">
          {Object.entries(groups).sort().map(([group, names]) => (
            <div key={group}>
              <div className="mb-1.5 text-xs font-semibold text-gray-400">{group}</div>
              <div className="space-y-1.5">
                {names.map((m) => {
                  const d = metrics[m]
                  return (
                    <Card key={m} className="px-3 py-2">
                      <div className="flex items-baseline gap-2">
                        <span className="font-mono text-xs text-indigo-700">{m}</span>
                        <span className="text-xs text-gray-500">{d?.label}</span>
                      </div>
                      {d && (
                        <>
                          <div className="mt-0.5 text-xs text-gray-700">{d.what}</div>
                          <div className="mt-0.5 text-xs text-gray-500">{d.why}</div>
                        </>
                      )}
                    </Card>
                  )
                })}
              </div>
            </div>
          ))}
        </div>
      </Section>
    </div>
  )
}

export default function Glossary() {
  const [bucket, setBucket] = useState<number>(3)
  const [tab, setTab] = useState<'buckets' | 'pipeline'>('buckets')
  const { data, loading, error } = useAsync(() => api.glossary(), [])

  const active = data?.buckets.find((b) => b.id === bucket)

  return (
    <div>
      <PageHeader
        title="Glossary"
        subtitle="What goes into a lead, why it is there, and what the history says about it"
      />

      <div className="mb-5 flex gap-2">
        {(['buckets', 'pipeline'] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium capitalize ${
              tab === t ? 'border-indigo-500 bg-indigo-50 text-indigo-700'
                        : 'border-gray-200 bg-white text-gray-600'}`}>
            {t === 'buckets' ? 'Horizons & setups' : 'How a lead is made'}
          </button>
        ))}
      </div>

      {loading && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}

      {data && tab === 'pipeline' && (
        <>
          <Section title="Pipeline — every lead passes through these in order">
            <div className="space-y-3">
              {data.pipeline.map((s, i) => (
                <Card key={s.step} className="p-4">
                  <div className="flex items-center gap-2">
                    <span className="flex h-5 w-5 items-center justify-center rounded-full bg-indigo-100 text-[11px] font-semibold text-indigo-700">
                      {i + 1}
                    </span>
                    <span className="text-sm font-semibold text-gray-900">{s.step}</span>
                  </div>
                  <div className="mt-1.5 text-xs text-gray-700">{s.what}</div>
                  <div className="mt-1 text-xs text-gray-500"><em>Why:</em> {s.why}</div>
                </Card>
              ))}
            </div>
          </Section>

          <Section title="Composite scoring (buckets 5–7)">
            <Card className="p-4">
              <p className="text-sm text-gray-700">{data.composite.what}</p>
              <ul className="mt-2 space-y-1.5">
                {data.composite.how.map((h) => (
                  <li key={h} className="text-xs leading-relaxed text-gray-600">· {h}</li>
                ))}
              </ul>
              <div className="mt-3 text-xs font-semibold text-gray-500">How to refine it</div>
              <ul className="mt-1 space-y-0.5">
                {data.composite.refine.map((r) => (
                  <li key={r} className="text-xs text-gray-600">→ {r}</li>
                ))}
              </ul>
            </Card>
          </Section>

          <Section title="Measurement grid">
            <Card className="px-4 py-3 text-xs text-gray-600">
              Every lead is evaluated at {data.grid.join(', ')} trading days —{' '}
              <em>regardless of which bucket issued it</em>. That lets the data say where a
              signal actually works instead of us assuming it from the horizon it was
              filed under.
            </Card>
          </Section>
        </>
      )}

      {data && tab === 'buckets' && (
        <>
          <div className="mb-5 flex flex-wrap gap-2">
            {data.buckets.map((b) => (
              <button key={b.id} onClick={() => setBucket(b.id)}
                className={`rounded-lg border px-3 py-2 text-left text-xs ${
                  b.id === bucket ? 'border-indigo-500 bg-indigo-50' : 'border-gray-200 bg-white'
                }`}>
                <div className="font-semibold text-gray-800">{b.name.replace(/_/g, ' ')}</div>
                <div className="text-gray-400">{b.label}</div>
              </button>
            ))}
          </div>
          {active && <BucketDetail b={active} metrics={data.metrics} />}
        </>
      )}
    </div>
  )
}
