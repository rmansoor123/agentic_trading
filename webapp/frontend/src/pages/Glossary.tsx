import { useState } from 'react'
import { api, type GlossaryResponse, type GlossaryBucket,
         type GlossaryParam } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { Card, PageHeader, Badge, Spinner, ErrorBanner } from '../components/ui'

/** Minimal markdown -> JSX. Enough for the decision log: headings, tables, lists,
 *  code fences and inline code. Not a general renderer. */
function Markdown({ src }: { src: string }) {
  const out: React.ReactNode[] = []
  const lines = src.split('\n')
  let i = 0
  const inline = (t: string, k: number) => {
    const parts = t.split(/(`[^`]+`|\*\*[^*]+\*\*)/g).filter(Boolean)
    return <span key={k}>{parts.map((p, j) =>
      p.startsWith('`') ? <code key={j} className="rounded bg-gray-100 px-1 font-mono text-[11px] text-indigo-700">{p.slice(1, -1)}</code>
      : p.startsWith('**') ? <strong key={j} className="font-semibold text-gray-900">{p.slice(2, -2)}</strong>
      : <span key={j}>{p}</span>)}</span>
  }
  while (i < lines.length) {
    const l = lines[i]
    if (l.startsWith('```')) {
      const buf: string[] = []
      i++
      while (i < lines.length && !lines[i].startsWith('```')) buf.push(lines[i++])
      i++
      out.push(<pre key={out.length} className="my-3 overflow-x-auto rounded-lg bg-gray-900 px-4 py-3 text-[11px] leading-relaxed text-gray-100">{buf.join('\n')}</pre>)
      continue
    }
    if (l.startsWith('|')) {
      const rows: string[][] = []
      while (i < lines.length && lines[i].startsWith('|')) {
        const cells = lines[i].split('|').slice(1, -1).map((c) => c.trim())
        if (!cells.every((c) => /^-+$/.test(c.replace(/:/g, '')))) rows.push(cells)
        i++
      }
      const [head, ...body] = rows
      out.push(
        <div key={out.length} className="my-3 overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="border-b border-gray-200">
              {head.map((h, j) => <th key={j} className="px-2 py-1.5 text-left font-semibold text-gray-600">{inline(h, j)}</th>)}
            </tr></thead>
            <tbody>{body.map((r, ri) => (
              <tr key={ri} className="border-b border-gray-50">
                {r.map((c, ci) => <td key={ci} className="px-2 py-1.5 align-top text-gray-700">{inline(c, ci)}</td>)}
              </tr>))}
            </tbody>
          </table>
        </div>)
      continue
    }
    if (/^#{1,4} /.test(l)) {
      const depth = l.match(/^#+/)![0].length
      const text = l.replace(/^#+ /, '')
      const cls = depth <= 2 ? 'mt-6 mb-2 text-sm font-bold text-gray-900'
                : 'mt-4 mb-1.5 text-xs font-semibold uppercase tracking-wide text-gray-500'
      out.push(<div key={out.length} className={cls}>{inline(text, 0)}</div>)
      i++; continue
    }
    if (/^[-*] /.test(l) || /^\d+\. /.test(l)) {
      const items: string[] = []
      while (i < lines.length && (/^[-*] /.test(lines[i]) || /^\d+\. /.test(lines[i]))) {
        items.push(lines[i].replace(/^([-*]|\d+\.) /, '')); i++
      }
      out.push(<ul key={out.length} className="my-2 space-y-1">
        {items.map((it, j) => <li key={j} className="text-xs leading-relaxed text-gray-700">· {inline(it, j)}</li>)}
      </ul>)
      continue
    }
    if (l.startsWith('> ')) {
      out.push(<div key={out.length} className="my-2 border-l-2 border-indigo-300 bg-indigo-50/50 px-3 py-2 text-xs text-gray-700">{inline(l.slice(2), 0)}</div>)
      i++; continue
    }
    if (l.trim() === '---') { out.push(<hr key={out.length} className="my-5 border-gray-200" />); i++; continue }
    if (l.trim()) { out.push(<p key={out.length} className="my-2 text-xs leading-relaxed text-gray-700">{inline(l, 0)}</p>) }
    i++
  }
  return <div>{out}</div>
}

/** Threshold values read live from config.yaml — never restated in the docs, so the
 *  page cannot claim a value the system is not using. */
function Params({ params }: { params: GlossaryParam[] }) {
  if (!params.length) return null
  return (
    <div className="mt-3">
      <div className="text-xs font-semibold text-gray-500">
        Thresholds <span className="font-normal text-gray-400">— live from config.yaml</span>
      </div>
      <div className="mt-1 overflow-x-auto">
        <table className="w-full text-xs">
          <tbody>
            {params.map((p) => (
              <tr key={p.key} className="border-b border-gray-50 last:border-0">
                <td className="py-1 pr-3 align-top font-mono text-[11px] text-indigo-700">{p.key}</td>
                <td className="py-1 pr-3 align-top font-semibold text-gray-900">
                  {p.value === null ? <span className="text-amber-700">not set</span> : String(p.value)}
                </td>
                <td className="py-1 pr-3 align-top text-gray-600">{p.label}</td>
                <td className="py-1 align-top text-gray-500">{p.why}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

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

                <Params params={s.params} />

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
            <Params params={b.params} />
          </Card>
        </Section>
      )}

      {b.params.length > 0 && b.setups.length === 0 && (
        <Section title="Bucket parameters"><Card className="p-4"><Params params={b.params} /></Card></Section>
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
  const [tab, setTab] = useState<'reference' | 'terms' | 'buckets' | 'pipeline' | 'decisions'>('reference')
  const { data, loading, error } = useAsync(() => api.glossary(), [])
  const { data: ref } = useAsync(() => api.reference(), [])
  const { data: dec } = useAsync(() => api.decisions(), [])

  const active = data?.buckets.find((b) => b.id === bucket)

  return (
    <div>
      <PageHeader
        title="Glossary"
        subtitle="What goes into a lead, why it is there, and what the history says about it"
      />

      <div className="mb-5 flex flex-wrap gap-2">
        {([['reference', 'Where things live'],
           ['terms', 'Terms & acronyms'],
           ['buckets', 'Horizons, setups & metrics'],
           ['pipeline', 'How a lead is made'],
           ['decisions', 'Decision log']] as const).map(([t, label]) => (
          <button key={t} onClick={() => setTab(t)}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
              tab === t ? 'border-indigo-500 bg-indigo-50 text-indigo-700'
                        : 'border-gray-200 bg-white text-gray-600'}`}>
            {label}
          </button>
        ))}
      </div>

      {tab === 'reference' && ref && (
        <>
          <Section title="Where each kind of information lives">
            <div className="space-y-2">
              {ref.layers.map((l) => (
                <Card key={l.what} className="px-4 py-3">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className="text-sm font-semibold text-gray-900">{l.what}</span>
                    <code className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[11px] text-indigo-700">{l.where}</code>
                  </div>
                  <div className="mt-1 text-xs leading-relaxed text-gray-600">{l.detail}</div>
                </Card>
              ))}
            </div>
          </Section>
          <Section title="Reproduce any finding">
            <div className="space-y-2">
              {ref.commands.map((c) => (
                <div key={c.label}>
                  <div className="mb-1 text-xs font-medium text-gray-600">{c.label}</div>
                  <pre className="overflow-x-auto rounded-lg bg-gray-900 px-3 py-2 text-[11px] text-gray-100">{c.cmd}</pre>
                </div>
              ))}
            </div>
          </Section>
        </>
      )}

      {tab === 'terms' && data && (
        <>
          {Object.entries(
            data.acronyms.reduce((acc, a) => {
              ;(acc[a.group] ??= []).push(a)
              return acc
            }, {} as Record<string, typeof data.acronyms>)
          ).sort(([a], [b]) => a.localeCompare(b)).map(([group, items]) => (
            <Section key={group} title={group}>
              <div className="space-y-3">
                {items.map((a) => (
                  <Card key={a.term} className="p-4">
                    <div className="flex flex-wrap items-baseline gap-2">
                      <span className="font-mono text-sm font-bold text-indigo-700">{a.term}</span>
                      <span className="text-sm text-gray-700">{a.expand}</span>
                    </div>
                    <div className="mt-1.5 text-xs leading-relaxed text-gray-700">{a.what}</div>
                    <div className="mt-2 rounded-md bg-gray-50 px-3 py-2 text-xs leading-relaxed text-gray-600">
                      <span className="font-semibold text-gray-700">How this system uses it: </span>
                      {a.how}
                    </div>
                    {a.example && (
                      <div className="mt-1.5 text-[11px] italic leading-relaxed text-gray-500">
                        {a.example}
                      </div>
                    )}
                  </Card>
                ))}
              </div>
            </Section>
          ))}
        </>
      )}

      {tab === 'decisions' && dec && (
        <Card className="px-5 py-4">
          {dec.error ? <ErrorBanner message={dec.error} /> : <Markdown src={dec.markdown} />}
        </Card>
      )}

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

          <Section title="Risk and portfolio settings">
            <Card className="p-4">
              <Params params={data.risk} />
              <div className="mt-2 text-[11px] text-gray-400">
                Publishing {data.top_n ?? '—'} leads per bucket.
              </div>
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
