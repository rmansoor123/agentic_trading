import { useMemo, useState, type FormEvent } from 'react'
import { api, type Idea, type IdeaScorecard } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { signedPct } from '../lib/format'
import { Card, PageHeader, Spinner, ErrorBanner, Empty, Badge } from '../components/ui'

const CHECKPOINTS = [1, 2, 3, 5, 10]

// Diverging tint for a return: blue up, red down, gray at zero (same scale as /market).
const UP = [42, 120, 214]
const DOWN = [227, 73, 72]
const MID = [240, 239, 236]
function tint(v: number | null | undefined, scale = 0.05): { background: string; color: string } {
  if (v == null || Number.isNaN(v)) return { background: 'transparent', color: '#9ca3af' }
  const t = Math.min(Math.abs(v) / scale, 1) * 0.85
  const pole = v >= 0 ? UP : DOWN
  const c = MID.map((m, i) => Math.round(m + (pole[i] - m) * t))
  return { background: `rgb(${c.join(',')})`, color: t > 0.55 ? '#ffffff' : '#1f2937' }
}
const ret = (v: unknown, dp = 1) => (typeof v === 'number' ? signedPct(v, dp) : '—')

function Segmented<T extends string | number>({ value, options, onChange }: {
  value: T; options: { value: T; label: string }[]; onChange: (v: T) => void
}) {
  return (
    <div className="flex rounded-lg border border-gray-200 bg-white p-0.5">
      {options.map((o) => (
        <button key={String(o.value)} type="button" onClick={() => onChange(o.value)}
                className={`rounded-md px-3 py-1 text-sm ${o.value === value ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

// ---- quick entry ------------------------------------------------------------------

function EntryBar({ buckets, onAdded }: { buckets: string[]; onAdded: (i: Idea) => void }) {
  const [ticker, setTicker] = useState('')
  const [direction, setDirection] = useState<'long' | 'short'>('long')
  const [bucket, setBucket] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [last, setLast] = useState<Idea | null>(null)
  const chosen = bucket || buckets[0] || ''

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!ticker.trim() || !chosen) return
    setBusy(true); setError(null)
    try {
      const idea = await api.addIdea({ ticker: ticker.trim(), direction, bucket: chosen, note })
      setLast(idea); setTicker(''); setNote('')
      onAdded(idea)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="p-5">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-xs font-medium text-gray-500">
          Ticker
          <input value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())} placeholder="NVDA"
                 autoFocus className="w-28 rounded-md border border-gray-200 px-3 py-2 text-sm font-semibold uppercase text-gray-900" />
        </label>
        <div className="flex flex-col gap-1 text-xs font-medium text-gray-500">
          Direction
          <Segmented value={direction} onChange={setDirection}
                     options={[{ value: 'long', label: 'Long' }, { value: 'short', label: 'Short' }]} />
        </div>
        <label className="flex flex-col gap-1 text-xs font-medium text-gray-500">
          Bucket
          <select value={chosen} onChange={(e) => setBucket(e.target.value)}
                  className="rounded-md border border-gray-200 bg-white px-3 py-2 text-sm text-gray-900">
            {buckets.map((b) => <option key={b}>{b}</option>)}
          </select>
        </label>
        <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs font-medium text-gray-500">
          Note (optional)
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="why"
                 className="rounded-md border border-gray-200 px-3 py-2 text-sm text-gray-900" />
        </label>
        <button type="submit" disabled={busy || !ticker.trim()}
                className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-40">
          {busy ? 'Adding…' : 'Add idea'}
        </button>
      </form>
      {error && <div className="mt-3"><ErrorBanner message={error} /></div>}
      {last && !error && (
        <div className="mt-3 text-sm text-gray-600">
          Added <span className="font-semibold text-gray-900">{last.ticker}</span> {last.direction} · {last.bucket} —
          enters at the {last.entry_basis} on {last.entry_date}
          {typeof last.entry_px === 'number' ? ` ($${last.entry_px.toFixed(2)})` : ' (price arrives with tonight\'s update)'}.
        </div>
      )}
    </Card>
  )
}

// ---- scorecard ----------------------------------------------------------------------

function Scorecard({ sc, checkpoint }: { sc: IdeaScorecard; checkpoint: number }) {
  const rows = sc.rows.filter((r) => r.checkpoint === checkpoint)
  return (
    <table className="tnum w-full text-sm">
      <thead>
        <tr className="text-xs text-gray-400">
          <th className="pb-2 text-left font-medium">Bucket</th>
          <th className="pb-2 text-right font-medium">Ideas scored</th>
          <th className="pb-2 text-right font-medium">Win rate</th>
          <th className="pb-2 text-right font-medium">Avg return</th>
          <th className="pb-2 text-right font-medium">Median</th>
          <th className="pb-2 text-right font-medium">Avg vs SPY</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={r.bucket} className={`border-t ${i === 0 ? 'border-gray-200 font-semibold' : 'border-gray-50'}`}>
            <td className="py-1.5 text-gray-900">{r.bucket}</td>
            <td className="py-1.5 text-right text-gray-500">{r.n || '—'}</td>
            <td className="py-1.5 text-right text-gray-900">
              {r.win_rate == null ? '—' : `${(r.win_rate * 100).toFixed(0)}%`}
            </td>
            {[r.avg_ret, r.median_ret, r.avg_excess].map((v, j) => (
              <td key={j} className="px-1 py-1 text-right">
                <span className="inline-block min-w-16 rounded px-1.5 py-0.5" style={tint(v)}>{ret(v, 2)}</span>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

// ---- idea list --------------------------------------------------------------------------

function IdeaRow({ idea, onDelete }: { idea: Idea; onDelete: (id: number) => void }) {
  const [confirm, setConfirm] = useState(false)
  return (
    <tr className="border-t border-gray-50">
      <td className="py-1.5 text-gray-500">{idea.entry_date}</td>
      <td className="py-1.5 font-semibold text-gray-900">{idea.ticker}</td>
      <td className="py-1.5"><Badge tone={idea.direction === 'long' ? 'indigo' : 'amber'}>{idea.direction}</Badge></td>
      <td className="py-1.5 text-gray-600">{idea.bucket}</td>
      <td className="py-1.5 text-right text-gray-500"
          title={idea.entered_date && idea.entered_date !== idea.entry_date ? `entered ${idea.entered_date} (first open)` : `at the ${idea.entry_basis}`}>
        {typeof idea.entry_px === 'number' ? idea.entry_px.toFixed(2) : '—'}
      </td>
      {CHECKPOINTS.map((k) => {
        const v = idea[`ret_${k}d`] as number | null
        return (
          <td key={k} className="px-0.5 py-1 text-right">
            <span className="inline-block min-w-14 rounded px-1.5 py-0.5" style={tint(v)}
                  title={`vs SPY ${ret(idea[`excess_${k}d`], 2)}`}>{ret(v)}</span>
          </td>
        )
      })}
      <td className="max-w-48 truncate py-1.5 pl-3 text-xs text-gray-400" title={idea.note}>{idea.note}</td>
      <td className="py-1.5 text-right">
        {confirm ? (
          <span className="whitespace-nowrap text-xs">
            <button className="font-medium text-red-600" onClick={() => onDelete(idea.id)}>Delete</button>
            <button className="ml-2 text-gray-400" onClick={() => setConfirm(false)}>Keep</button>
          </span>
        ) : (
          <button className="text-xs text-gray-300 hover:text-gray-500" onClick={() => setConfirm(true)}
                  aria-label={`Delete ${idea.ticker} idea`}>✕</button>
        )}
      </td>
    </tr>
  )
}

// ---- page -----------------------------------------------------------------------------------

export default function Ideas() {
  const [firstOnly, setFirstOnly] = useState(false)
  const [dirFilter, setDirFilter] = useState<'' | 'long' | 'short'>('')
  const [checkpoint, setCheckpoint] = useState(3)
  const [bucketFilter, setBucketFilter] = useState('')
  const [shown, setShown] = useState(100)

  const buckets = useAsync(() => api.ideaBuckets(), [])
  const sc = useAsync(() => api.ideaScorecard({ first_only: firstOnly, direction: dirFilter || undefined }),
                      [firstOnly, dirFilter])
  const list = useAsync(() => api.ideas({ bucket: bucketFilter || undefined, direction: dirFilter || undefined }),
                        [bucketFilter, dirFilter])
  const names = useMemo(() => (buckets.data ?? []).filter((b) => b.active).map((b) => b.name), [buckets.data])

  const refresh = () => { sc.reload(); list.reload() }
  async function remove(id: number) {
    await api.deleteIdea(id)
    refresh()
  }

  return (
    <div className="space-y-8">
      <PageHeader title="My Ideas"
                  subtitle="Your short-term trade ideas, scored automatically at 1, 2, 3, 5 and 10 trading days." />

      {buckets.error && <ErrorBanner message={buckets.error} />}
      <EntryBar buckets={names} onAdded={refresh} />

      <section className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-gray-900">How they did</h2>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Segmented value={checkpoint} onChange={setCheckpoint}
                       options={CHECKPOINTS.map((k) => ({ value: k, label: `${k}d` }))} />
            <Segmented value={dirFilter} onChange={setDirFilter}
                       options={[{ value: '', label: 'All' }, { value: 'long', label: 'Long' }, { value: 'short', label: 'Short' }]} />
            <Segmented value={firstOnly ? 'first' : 'all'} onChange={(v) => setFirstOnly(v === 'first')}
                       options={[{ value: 'all', label: 'Every listing' }, { value: 'first', label: 'First mention' }]} />
          </div>
        </div>
        <Card className="overflow-x-auto p-5">
          <div className="mb-3 text-xs text-gray-500">
            Return from entry to the close {checkpoint} trading day{checkpoint > 1 ? 's' : ''} later, signed by direction
            (a short scores when the stock falls). A win is any positive return. "Vs SPY" subtracts SPY over the same days.
            {firstOnly ? ' Counting only the first time each ticker was listed in a bucket.' : ' A ticker listed on several days counts each day.'}
          </div>
          {sc.error ? <ErrorBanner message={sc.error} /> : !sc.data ? <Spinner /> :
            <Scorecard sc={sc.data} checkpoint={checkpoint} />}
        </Card>
      </section>

      <section className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-gray-900">All ideas</h2>
          <select value={bucketFilter} onChange={(e) => { setBucketFilter(e.target.value); setShown(100) }}
                  className="ml-auto rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm">
            <option value="">All buckets</option>
            {names.map((b) => <option key={b}>{b}</option>)}
          </select>
        </div>
        <Card className="overflow-x-auto p-5">
          {list.error ? <ErrorBanner message={list.error} /> : !list.data ? <Spinner /> :
            list.data.length === 0 ? <Empty message="No ideas yet — add one above." /> : (
              <>
                <table className="tnum w-full text-sm">
                  <thead>
                    <tr className="text-xs text-gray-400">
                      <th className="pb-2 text-left font-medium">Date</th>
                      <th className="pb-2 text-left font-medium">Ticker</th>
                      <th className="pb-2 text-left font-medium">Side</th>
                      <th className="pb-2 text-left font-medium">Bucket</th>
                      <th className="pb-2 text-right font-medium">Entry</th>
                      {CHECKPOINTS.map((k) => <th key={k} className="pb-2 text-right font-medium">{k}d</th>)}
                      <th className="pb-2 pl-3 text-left font-medium">Note</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {list.data.slice(0, shown).map((i) => <IdeaRow key={i.id} idea={i} onDelete={remove} />)}
                  </tbody>
                </table>
                <div className="mt-3 flex items-center justify-between text-xs text-gray-400">
                  <span>Showing {Math.min(shown, list.data.length)} of {list.data.length}</span>
                  {shown < list.data.length && (
                    <button className="font-medium text-indigo-600" onClick={() => setShown(shown + 200)}>Show more</button>
                  )}
                </div>
              </>
            )}
        </Card>
      </section>
    </div>
  )
}
