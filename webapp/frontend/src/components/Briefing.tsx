import { useState } from 'react'
import { api, type BriefingEvent, type BriefingIdea, type BriefingMove, type BriefingResponse } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { Card, Badge, Spinner, ErrorBanner, Empty } from './ui'

function pct(x: number | null | undefined, digits = 1): string {
  return x == null ? '—' : `${x >= 0 ? '+' : ''}${(x * 100).toFixed(digits)}%`
}
function money(x: number | null | undefined): string {
  return x == null ? '—' : `$${x.toFixed(2)}`
}
function gapClass(x: number | null | undefined): string {
  return x == null ? 'text-gray-400' : x > 0 ? 'text-emerald-700' : x < 0 ? 'text-red-700' : 'text-gray-600'
}
function Flag({ flag }: { flag: string }) {
  if (!flag) return null
  const tone = flag === 'past target' ? 'green' : flag === 'big gap' ? 'amber' : 'red'
  return <Badge tone={tone}>{flag}</Badge>
}
const REGIME_TONE: Record<string, 'green' | 'red' | 'gray'> = { 'risk-on': 'green', 'risk-off': 'red', neutral: 'gray' }

function Moves({ title, rows, note }: { title: string; rows: BriefingMove[]; note?: string }) {
  return (
    <Card className="p-4">
      <div className="mb-2 flex items-baseline justify-between">
        <div className="text-sm font-semibold text-gray-800">{title}</div>
        {note && <div className="text-xs text-gray-400">{note}</div>}
      </div>
      {rows.length === 0 ? <Empty message="No prices yet" /> : (
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-gray-400">
              <th className="py-1">Ticker</th><th className="text-right">Last close</th><th className="text-right">Now</th><th className="text-right">Gap</th><th />
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.ticker}-${r.side ?? ''}`} className="border-t border-gray-100">
                  <td className="py-1 font-medium text-gray-800">{r.ticker}{r.side && <span className="ml-1 text-xs text-gray-400">{r.side}</span>}</td>
                  <td className="tnum text-right text-gray-500">{money(r.prev_close)}</td>
                  <td className="tnum text-right">{money(r.price)}</td>
                  <td className={`tnum text-right font-medium ${gapClass(r.gap)}`}>{pct(r.gap)}</td>
                  <td className="pl-2 text-right"><Flag flag={r.flag} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

function Ideas({ rows }: { rows: BriefingIdea[] }) {
  const [onlyFlags, setOnlyFlags] = useState(true)
  const shown = onlyFlags ? rows.filter((r) => r.flag) : rows
  return (
    <Card className="p-4">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <div className="text-sm font-semibold text-gray-800">Today's ideas at the open</div>
        <label className="flex items-center gap-1.5 text-xs text-gray-500">
          <input type="checkbox" checked={onlyFlags} onChange={(e) => setOnlyFlags(e.target.checked)} />
          only flagged ({rows.filter((r) => r.flag).length} of {rows.length})
        </label>
      </div>
      {shown.length === 0 ? <Empty message="No idea is past its stop or target, and none gapped 4%+" /> : (
        <div className="max-h-96 overflow-x-auto overflow-y-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-gray-400">
              <th className="py-1">Ticker</th><th>Side</th><th>Styles</th><th className="text-right">Conviction</th>
              <th className="text-right">Entry</th><th className="text-right">Stop</th><th className="text-right">Target</th>
              <th className="text-right">Now</th><th className="text-right">Gap</th><th />
            </tr></thead>
            <tbody>
              {shown.map((r) => (
                <tr key={`${r.ticker}-${r.side}`} className="border-t border-gray-100">
                  <td className="py-1 font-medium text-gray-800">{r.ticker}</td>
                  <td><Badge tone={r.side === 'long' ? 'green' : 'red'}>{r.side}</Badge></td>
                  <td className="text-xs text-gray-500">{r.styles}</td>
                  <td className="tnum text-right">{r.conviction ?? '—'}</td>
                  <td className="tnum text-right text-gray-500">{money(r.entry)}</td>
                  <td className="tnum text-right text-gray-500">{money(r.stop)}</td>
                  <td className="tnum text-right text-gray-500">{money(r.target)}</td>
                  <td className="tnum text-right">{money(r.price)}</td>
                  <td className={`tnum text-right font-medium ${gapClass(r.gap)}`}>{pct(r.gap)}</td>
                  <td className="pl-2 text-right"><Flag flag={r.flag} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="mt-2 text-[11px] text-gray-400">
        "big gap" = 4%+ either way. Fading gaps that size came close in the intraday lab but did not pass, so it is context, not a signal.
      </div>
    </Card>
  )
}

function Events({ title, rows }: { title: string; rows: BriefingEvent[] }) {
  return (
    <div>
      <div className="mb-1 text-xs font-medium uppercase tracking-wide text-gray-400">{title}</div>
      {rows.length === 0 ? <div className="text-sm text-gray-400">None</div> : (
        <ul className="space-y-1 text-sm">
          {rows.map((e, i) => (
            <li key={i} className="flex flex-wrap items-baseline gap-x-2">
              <span className="tnum text-gray-500">{title === 'Today' ? e.et_time : `${e.et_date.slice(5)} ${e.et_time}`} ET</span>
              <span className={e.importance === 'high' ? 'font-semibold text-gray-900' : 'text-gray-700'}>{e.event}</span>
              {e.importance === 'high' && <Badge tone="amber">high</Badge>}
              <span className="text-xs text-gray-400">
                {e.actual != null ? `actual ${e.actual}${e.unit} · ` : ''}est {e.estimate ?? '—'}{e.estimate != null ? e.unit : ''} · prev {e.previous ?? '—'}{e.previous != null ? e.unit : ''}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** Set when a weekday's 5:45 AM PT build should have run but the stored briefing is older. */
function missingToday(briefingDay: string | undefined): boolean {
  const et = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }))
  const day = `${et.getFullYear()}-${String(et.getMonth() + 1).padStart(2, '0')}-${String(et.getDate()).padStart(2, '0')}`
  const weekday = et.getDay() >= 1 && et.getDay() <= 5
  return weekday && et.getHours() >= 9 && briefingDay != null && briefingDay < day
}

function StatusNotice({ b }: { b: BriefingResponse }) {
  const status = b.status ?? (b.priced ? 'ok' : 'failed')
  const at = (t?: string) => `${t?.slice(11, 16)} ET`
  const retry = b.retrying ? ' Retrying every 5 minutes until the 9:30 ET open — reload to check.' : ''
  let red = true
  let title = ''
  let text = ''
  if (missingToday(b.today)) {
    title = `No briefing was built today — this one is from ${b.today}`
    text = 'The scheduled run did not happen (the Mac may have been off). Gaps and flags below are out of date.'
  } else if (status === 'failed') {
    title = `Briefing failed — no pre-market prices for ${b.today}`
    text = `The data vendor could not be reached at ${at(b.generated_at)}. Ideas are listed without gaps or stop/target flags, and "None" below may only mean missing data.${retry}`
  } else if (b.refresh_failed_at) {
    red = false
    title = `Latest refresh failed at ${at(b.refresh_failed_at)}`
    text = `Prices below are from ${at(b.generated_at)}.${retry}`
  } else if (status === 'partial') {
    red = false
    title = 'Economic calendar missing'
    text = `Prices are fine, but today's events could not be loaded.${retry}`
  } else return null
  return (
    <div role="alert" className={`rounded-lg border px-4 py-3 text-sm ${red ? 'border-red-200 bg-red-50 text-red-800' : 'border-amber-200 bg-amber-50 text-amber-800'}`}>
      <div className="font-semibold">{title}</div>
      <div className="mt-0.5 text-xs">{text}</div>
    </div>
  )
}

function OptionsNotice() {
  const { data: o } = useAsync(() => api.optionsStatus(), [])
  if (!o) return null
  const failedToday = o.status != null && o.status !== 'ok' && o.date != null && !o.missed.includes(o.date)
  if (!o.missed.length && !failedToday) return null
  return (
    <div role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      <div className="font-semibold">Options data is incomplete</div>
      <ul className="mt-0.5 text-xs">
        {failedToday && (
          <li>{o.date}: {o.status === 'partial' ? `only ${o.underlyings} stocks saved` : 'no snapshot yet'}
            {o.reason === 'login' ? ' — Schwab needs a new login' : o.reason === 'network' ? ' — Schwab could not be reached' : ''}
            {o.retrying ? ', retrying until 8 PM ET' : ''}.</li>
        )}
        {o.missed.length > 0 && <li>No snapshot for {o.missed.join(', ')}. Schwab keeps no history, so missed days can't be recovered.</li>}
      </ul>
    </div>
  )
}

export default function Briefing() {
  const { data: b, loading, error } = useAsync(() => api.briefing(), [])
  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={error} />
  if (!b || !b.available) return <Empty message="No briefing yet — it is built weekdays at 5:45 and 6:15 AM PT" />
  const book = b.book
  const earnToday = b.earnings?.today ?? []
  const earnWeek = b.earnings?.week ?? []
  const sd = b.schwab_login_days
  return (
    <div className="space-y-4">
      <StatusNotice b={b} />
      <OptionsNotice />
      {sd != null && sd <= 2 && (
        <div className={`rounded-lg border px-4 py-2 text-sm ${sd <= 0 ? 'border-red-200 bg-red-50 text-red-800' : 'border-amber-200 bg-amber-50 text-amber-800'}`}>
          {sd <= 0
            ? 'Schwab market-data login has expired — options snapshots are paused. Ask Claude for a new login link (about a minute).'
            : `Schwab market-data login expires in ${sd < 1 ? `${Math.round(sd * 24)} hours` : `${sd.toFixed(1)} days`} — ask Claude for a new login link before then.`}
        </div>
      )}
      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
          <div><span className="text-gray-400">Briefing for </span><span className="font-semibold text-gray-900">{b.today}</span>
            <span className="ml-2 text-xs text-gray-400">built {b.generated_at?.slice(11, 16)} ET · vs close of {b.last_session}</span></div>
          {b.regime && (
            <div className="flex items-center gap-2">
              <span className="text-gray-400">Market View</span>
              <Badge tone={REGIME_TONE[b.regime.label] ?? 'gray'}>{b.regime.label}</Badge>
              <span className="tnum text-xs text-gray-500">score {b.regime.composite.toFixed(2)} ({b.regime.date})</span>
            </div>
          )}
          {sd != null && sd > 2 && (
            <div className="text-xs text-gray-400">Schwab login {sd.toFixed(1)} days left</div>
          )}
          {book && (
            <div><span className="text-gray-400">Daily Book pre-market </span>
              <span className="tnum">longs <span className={gapClass(book.long_gap)}>{pct(book.long_gap, 2)}</span> · shorts <span className={gapClass(book.short_gap)}>{pct(book.short_gap, 2)}</span></span>
              <span className="ml-1 text-xs text-gray-400">({book.priced}/{book.names} priced)</span></div>
          )}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-4">
          <div className="mb-2 text-sm font-semibold text-gray-800">Economic calendar (US)</div>
          <div className="space-y-3">
            <Events title="Today" rows={b.economy?.today ?? []} />
            <Events title="Next 7 days" rows={(b.economy?.week ?? []).filter((e) => e.importance === 'high')} />
          </div>
        </Card>
        <Card className="p-4">
          <div className="mb-2 text-sm font-semibold text-gray-800">Earnings — your watchlist, ideas and the book</div>
          <div className="mb-1 text-xs font-medium uppercase tracking-wide text-gray-400">Today</div>
          {earnToday.length === 0 ? <div className="mb-3 text-sm text-gray-400">None</div> : (
            <ul className="mb-3 space-y-1 text-sm">
              {earnToday.map((e) => (
                <li key={e.ticker} className="flex flex-wrap gap-x-2">
                  <span className="font-medium text-gray-800">{e.ticker}</span>
                  <span className="text-gray-500">{e.timing === 'before' ? 'before open' : e.timing === 'after' ? 'after close' : 'time n/a'}</span>
                  {e.actual != null
                    ? <span className={gapClass(e.surprise)}>actual {e.actual} vs est {e.estimate ?? '—'} ({pct(e.surprise, 0)})</span>
                    : <span className="text-gray-400">est {e.estimate ?? '—'}</span>}
                </li>
              ))}
            </ul>
          )}
          <div className="mb-1 text-xs font-medium uppercase tracking-wide text-gray-400">Next 7 days</div>
          {earnWeek.length === 0 ? <div className="text-sm text-gray-400">None scheduled</div> : (
            <div className="flex flex-wrap gap-1.5 text-sm">
              {earnWeek.map((e) => <Badge key={e.ticker}>{e.ticker} {e.report_date.slice(5)}</Badge>)}
            </div>
          )}
        </Card>
      </div>

      <Ideas rows={b.ideas ?? []} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Moves title="Watchlist" rows={b.watchlist ?? []} note="largest moves first" />
        <Moves title="Daily Book — biggest movers" rows={book?.movers ?? []} />
      </div>
    </div>
  )
}
