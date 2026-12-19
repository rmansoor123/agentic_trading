import { useEffect, useRef, useState } from 'react'
import { api, type IntradayStatus, type IntradayLead, type Movers, type MoverRow, type NetBuy } from '../lib/api'
import { usd, num, signedPct } from '../lib/format'
import { Card, PageHeader, Button, Badge, Empty } from '../components/ui'

type PriceMap = Record<string, { price: number; vwap: number | null; day_volume: number }>

const SIGNAL_TONE: Record<string, 'green' | 'red' | 'amber' | 'indigo' | 'gray'> = {
  orb: 'indigo', level: 'green', vwap: 'amber', volume: 'red',
}

const GROUPS: { key: string; label: string }[] = [
  { key: 'indices', label: 'Indices' }, { key: 'sectors', label: 'Sectors' },
  { key: 'themes', label: 'Themes & factors' }, { key: 'cross_asset', label: 'Cross-asset' },
  { key: 'broad_etfs', label: 'Broad ETFs' }, { key: 'stocks', label: 'Stocks' },
]

const MOVERS_REFRESH_MS = 60_000
const NETBUY_REFRESH_MS = 15_000

/** Cumulative net buying since the open: a tiny line, green above zero, red below. */
function Sparkline({ points }: { points: [number, number][] }) {
  if (points.length < 2) return null
  const w = 56, h = 16
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1])
  const x0 = Math.min(...xs), x1 = Math.max(...xs)
  const lo = Math.min(0, ...ys), hi = Math.max(0, ...ys)
  const sx = (x: number) => (x1 > x0 ? ((x - x0) / (x1 - x0)) * w : 0)
  const sy = (y: number) => (hi > lo ? h - ((y - lo) / (hi - lo)) * h : h / 2)
  const d = points.map((p, i) => `${i ? 'L' : 'M'}${sx(p[0]).toFixed(1)},${sy(p[1]).toFixed(1)}`).join('')
  const last = ys[ys.length - 1]
  return (
    <svg width={w} height={h} className="inline-block align-middle" aria-hidden="true">
      <line x1={0} x2={w} y1={sy(0)} y2={sy(0)} stroke="currentColor" strokeOpacity={0.15} />
      <path d={d} fill="none" strokeWidth={1.5} stroke={last >= 0 ? '#16a34a' : '#dc2626'} />
    </svg>
  )
}

/** One honest sentence about what the system is doing — never an ambiguous empty panel. */
function statusLine(s: IntradayStatus | null, leadCount: number):
    { tone: 'green' | 'amber' | 'gray'; text: string; hint?: string } {
  if (!s) return { tone: 'gray', text: 'Loading…' }
  if (s.running && s.stalled)
    return { tone: 'amber', text: 'Feed stalled — no ticks received for 60s',
             hint: 'The socket is connected but silent. The market may have closed, or the feed may have dropped.' }
  if (s.running)
    return { tone: 'green',
             text: `Live · ${s.watchlist.length} symbols · ${leadCount} leads today`,
             hint: s.late_start
               ? 'Connected mid-session: opening-range and volume signals are disarmed (they need the 09:30 open).'
               : s.restored_ticks ? `Resumed today's session from ${num(s.restored_ticks, 0)} saved ticks.` : undefined }
  if (s.market_state === 'open')
    return { tone: 'amber', text: 'Market open · not connected',
             hint: 'Press Load intraday to stream live prices and signals.' }
  const when = new Date(s.next_open)
  const day = when.toLocaleDateString(undefined, { weekday: 'short' })
  const time = when.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
  return { tone: 'gray',
           text: s.market_state === 'before_open'
             ? `Market opens ${time}` : `Market closed · opens ${day} ${time}`,
           hint: 'Live signals need an open market. Nothing is streamed outside regular hours.' }
}

/** Parse a free-text ticker list (comma/space/newline separated) → clean, deduped. */
function parseTickers(text: string): string[] {
  const seen = new Set<string>()
  for (const raw of text.split(/[\s,]+/)) {
    const t = raw.trim().toUpperCase()
    if (t) seen.add(t)
  }
  return [...seen]
}

const tone = (x: number | null | undefined) =>
  x == null ? 'text-gray-400' : x > 0 ? 'text-emerald-700' : x < 0 ? 'text-red-600' : 'text-gray-500'

/** Contribution to the index in percentage points (weight × return). */
const pts = (c: number) => `${c >= 0 ? '+' : ''}${(c * 100).toFixed(2)}`

/** Quote times in New York time — the session's own clock, whatever the viewer's zone. */
const clock = (epoch: number | null | undefined) =>
  epoch ? `${new Date(epoch * 1000).toLocaleTimeString('en-US',
    { hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' })} ET` : '—'

export default function Live() {
  const [status, setStatus] = useState<IntradayStatus | null>(null)
  const [addText, setAddText] = useState('')
  const [addGroup, setAddGroup] = useState('stocks')
  const [wlError, setWlError] = useState<string | null>(null)
  const [prices, setPrices] = useState<PriceMap>({})
  const [leads, setLeads] = useState<IntradayLead[]>([])
  const [movers, setMovers] = useState<Movers | null>(null)
  const [netBuy, setNetBuy] = useState<Record<string, NetBuy>>({})
  const esRef = useRef<EventSource | null>(null)

  const refreshStatus = () => api.intradayStatus().then(setStatus).catch(() => {})
  const refreshMovers = () => api.liveMovers(10).then(setMovers).catch(() => {})
  const refreshNetBuy = () => api.intradayNetBuy().then(setNetBuy).catch(() => {})

  // Reattach to a session that is already streaming (started elsewhere, or before a
  // page reload). Without this the status badge reads "streaming" while no EventSource
  // is open, so no prices or leads ever arrive.
  useEffect(() => {
    api.intradayStatus().then((st) => {
      setStatus(st)
      if (!st.running) return
      setPrices(st.prices || {})
      openStream()
      // Seed from the journal so leads already fired today are visible, not just
      // the ones arriving after this connection opens.
      api.intradayLeads()
        .then((all) => {
          const startOfDay = new Date(new Date().toDateString()).getTime() / 1000
          setLeads(all.filter((l) => l.ts >= startOfDay).sort((a, b) => b.ts - a.ts).slice(0, 200))
        })
        .catch(() => {})
    }).catch(() => {})
    refreshMovers()
    refreshNetBuy()
    const id = window.setInterval(refreshMovers, MOVERS_REFRESH_MS)
    const nb = window.setInterval(refreshNetBuy, NETBUY_REFRESH_MS)
    return () => { window.clearInterval(id); window.clearInterval(nb) }
  }, [])

  useEffect(() => () => closeStream(), [])

  function openStream() {
    if (esRef.current) return
    const es = new EventSource('/api/intraday/stream')
    es.onmessage = (m) => {
      const evt = JSON.parse(m.data)
      if (evt.type === 'price') {
        setPrices((p) => ({ ...p, [evt.ticker]: { price: evt.price, vwap: evt.vwap, day_volume: evt.day_volume } }))
      } else if (evt.type === 'lead') {
        setLeads((ls) => [evt as IntradayLead, ...ls].slice(0, 200))
      }
    }
    esRef.current = es
  }
  function closeStream() { esRef.current?.close(); esRef.current = null }

  async function start() {
    const st = await api.intradayStart('live')   // the saved watchlist; replay is test-only
    setStatus(st); setPrices(st.prices || {}); openStream()
  }
  async function purge() {
    if (!window.confirm("Delete today's temporary live data (ticks and quote polls)? Leads are kept.")) return
    await api.intradayPurge(); refreshStatus(); refreshMovers()
  }

  async function addTickers() {
    const ts = parseTickers(addText)
    if (!ts.length) return
    setWlError(null)
    try {
      await api.intradaySetWatchlist(ts, [], addGroup)
      setAddText('')
    } catch (e) {
      setWlError((e as Error).message)
    }
    refreshStatus()
  }
  async function removeTicker(t: string) {
    setWlError(null)
    await api.intradaySetWatchlist([], [t]); refreshStatus()
  }

  const running = status?.running
  const watchlist = status?.watchlist ?? []
  const cap = status?.watchlist_cap ?? 50
  const groupOf: Record<string, string> = {}
  for (const it of status?.saved_watchlist ?? []) groupOf[it.ticker] = it.group
  const grouped = GROUPS.map((g) => ({ ...g, tickers: watchlist.filter((t) => (groupOf[t] ?? 'stocks') === g.key) }))
    .filter((g) => g.tickers.length)
  const line = statusLine(status ?? null, leads.length)

  function rowFor(t: string) {
    const p = prices[t]
    const q = movers?.watchlist?.[t]
    const price = p?.price ?? q?.price
    // day change: stream price against the previous close implied by the delayed quote
    const prev = q ? q.price / (1 + q.ret) : null
    const ret = price != null && prev ? price / prev - 1 : null
    return { p, q, price, ret }
  }

  return (
    <div>
      <PageHeader title="Live" subtitle="Your live watchlist, streamed in real time, and what is moving the S&P 500">
        {!running && status?.can_connect && <Button onClick={start}>Load intraday</Button>}
      </PageHeader>

      <Card className="mb-4 px-4 py-3">
        <div className="flex items-center gap-3">
          <span className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${
            line.tone === 'green' ? 'bg-green-500' : line.tone === 'amber' ? 'bg-amber-500' : 'bg-gray-300'}`} />
          <div>
            <div className="text-sm font-semibold text-gray-900">{line.text}</div>
            {line.hint && <div className="mt-0.5 text-xs text-gray-500">{line.hint}</div>}
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_1.2fr]">
        <Card className="overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-gray-100 px-4 py-3 text-sm font-semibold text-gray-700">
            <span>
              Watchlist{' '}
              <span className={watchlist.length >= cap ? 'text-red-600' : 'text-gray-400'}
                    data-testid="wl-count">{watchlist.length} / {cap}</span>
            </span>
            <div className="flex items-center gap-2">
              <input
                value={addText}
                onChange={(e) => setAddText(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') addTickers() }}
                placeholder="add tickers"
                aria-label="Tickers to add"
                className="w-28 rounded-md border border-gray-300 px-2 py-1 text-xs uppercase focus:border-indigo-500 focus:outline-none"
              />
              <select value={addGroup} onChange={(e) => setAddGroup(e.target.value)} aria-label="Group"
                className="rounded-md border border-gray-300 px-1 py-1 text-xs font-normal">
                {GROUPS.map((g) => <option key={g.key} value={g.key}>{g.label}</option>)}
              </select>
              <button onClick={addTickers} disabled={watchlist.length >= cap}
                className="rounded-md bg-indigo-600 px-2 py-1 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-40">Add</button>
            </div>
          </div>
          {wlError && <div className="border-b border-red-100 bg-red-50 px-4 py-2 text-xs text-red-700">{wlError}</div>}
          {watchlist.length === 0 ? (
            <Empty message="No saved watchlist — the 25 most liquid common stocks are used when you connect." />
          ) : (
            <div className="max-h-[70vh] overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-white">
                  <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
                    <th className="px-4 py-2 font-medium">Ticker</th>
                    <th className="px-3 py-2 text-right font-medium">Price</th>
                    <th className="px-3 py-2 text-right font-medium">Day</th>
                    <th className="px-3 py-2 text-right font-medium">VWAP</th>
                    <th className="px-3 py-2 text-right font-medium" title="Consolidated volume vs its 20-day average at this time of day (delayed quotes)">RVOL</th>
                    <th className="px-3 py-2 text-right font-medium" title="Net buying since the open: (buyer- minus seller-initiated volume) / volume, by the tick rule on the live stream (one exchange). The line is cumulative net shares by minute.">Net buy</th>
                    <th className="px-2 py-2"></th>
                  </tr>
                </thead>
                {grouped.map((g) => (
                  <tbody key={g.key}>
                    <tr><td colSpan={7} className="bg-gray-50 px-4 py-1 text-[11px] font-semibold uppercase tracking-wide text-gray-500">
                      {g.label} <span className="font-normal text-gray-400">({g.tickers.length})</span></td></tr>
                    {g.tickers.map((t) => {
                      const { p, q, price, ret } = rowFor(t)
                      return (
                        <tr key={t} className="border-b border-gray-50">
                          <td className="px-4 py-1.5 font-semibold text-gray-900">{t}</td>
                          <td className="tnum px-3 py-1.5 text-right">{price != null ? usd(price, 2) : '—'}</td>
                          <td className={`tnum px-3 py-1.5 text-right ${tone(ret)}`}>{ret != null ? signedPct(ret, 2) : '—'}</td>
                          <td className="tnum px-3 py-1.5 text-right text-gray-500">{p?.vwap ? usd(p.vwap, 2) : '—'}</td>
                          <td className="tnum px-3 py-1.5 text-right text-gray-500">{q?.rvol != null ? `${num(q.rvol, 1)}×` : '—'}</td>
                          <td className={`tnum whitespace-nowrap px-3 py-1.5 text-right ${tone(netBuy[t]?.ratio)}`} data-testid={`netbuy-${t}`}>
                            {netBuy[t]?.ratio != null
                              ? <><Sparkline points={netBuy[t].points} /> <span className="ml-1">{signedPct(netBuy[t].ratio as number, 0)}</span></>
                              : '—'}
                          </td>
                          <td className="px-2 py-1.5 text-right">
                            <button onClick={() => removeTicker(t)} title={`remove ${t}`} aria-label={`remove ${t}`}
                              className="text-gray-300 hover:text-red-500">✕</button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                ))}
              </table>
            </div>
          )}
          <div className="flex items-center justify-between border-t border-gray-100 px-4 py-3">
            <span className="text-xs text-gray-400">Live data is temporary — deleted after 8 PM ET.</span>
            <Button variant="secondary" onClick={purge}>Purge today's live data</Button>
          </div>
        </Card>

        <Card className="overflow-hidden">
          <div className="border-b border-gray-100 px-4 py-3 text-sm font-semibold text-gray-700">
            Live leads {leads.length ? <span className="text-gray-400">({leads.length})</span> : null}
          </div>
          {leads.length === 0 ? (
            <Empty message="Leads stream in here as signals fire." />
          ) : (
            <div className="max-h-[70vh] divide-y divide-gray-50 overflow-y-auto">
              {leads.map((l, i) => (
                <div key={i} className="flex items-start gap-3 px-4 py-3">
                  <Badge tone={SIGNAL_TONE[l.signal] ?? 'gray'}>{l.signal}</Badge>
                  <div className="flex-1">
                    <div className="text-sm">
                      <span className="font-semibold text-gray-900">{l.ticker}</span>{' '}
                      <span className="text-gray-500">{l.direction}</span> @ {usd(l.price, 2)}
                    </div>
                    <div className="text-xs text-gray-500">{l.detail}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <MoversPanel m={movers} />
    </div>
  )
}

function MoversPanel({ m }: { m: Movers | null }) {
  const poll = m?.poll ?? {}
  const hasData = !!m && m.n_fresh > 0
  return (
    <Card className="mt-6 overflow-hidden">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-gray-100 px-4 py-3">
        <div className="text-sm font-semibold text-gray-700">What's moving the S&amp;P 500</div>
        <div className="text-xs text-gray-500" data-testid="poll-status">
          {hasData ? <>Quotes as of {clock(m!.as_of)} (15–20 min delayed) · </> : null}
          {poll.rounds ? <>{poll.rounds} polls · {num(poll.calls_spent ?? 0, 0)} API calls today</> : 'No polls yet today'}
          {poll.usage ? <> · account {num(poll.usage.used, 0)} / {num(poll.usage.limit, 0)}</> : null}
          {poll.pace && poll.pace !== 'normal' ? <> · <span className="text-amber-700">{poll.pace}</span></> : null}
          {poll.stopped ? <> · <span className="text-amber-700">stopped: {poll.stopped}</span></> : null}
        </div>
      </div>
      {!hasData ? (
        <Empty message="The poller runs 9:30 AM–4:00 PM ET on trading days (every 5 min, 15–20 min delayed). Movers appear after the first round of today's quotes." />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 border-b border-gray-100 px-4 py-3 sm:grid-cols-4">
            <Metric label="Index move (sum of weight × return)" value={signedPct(m!.index_move, 2)} cls={tone(m!.index_move)} />
            <Metric label="Advancers / decliners" value={`${m!.advancers} / ${m!.decliners}`} />
            <Metric label="Names with today's quote" value={`${m!.n_fresh} of ${m!.n_holdings}`} />
            <Metric label="Volume curve" value={m!.curve_source === 'measured' ? 'Measured U-shape' : 'Linear (no history yet)'} />
          </div>
          <div className="grid grid-cols-1 gap-0 lg:grid-cols-3">
            <MoverTable title="Pushing the index up" rows={m!.top_up} />
            <MoverTable title="Pulling the index down" rows={m!.top_down} />
            <div className="border-t border-gray-100 lg:border-l lg:border-t-0">
              <div className="px-4 py-2 text-xs font-semibold uppercase tracking-wide text-gray-500">Sectors (pts of index)</div>
              <table className="w-full text-sm">
                <tbody>
                  {m!.sectors.map((s) => (
                    <tr key={s.sector} className="border-b border-gray-50">
                      <td className="px-4 py-1.5 text-gray-800">{s.sector}</td>
                      <td className={`tnum px-3 py-1.5 text-right ${tone(s.ret)}`}>{s.ret != null ? signedPct(s.ret, 2) : '—'}</td>
                      <td className={`tnum px-4 py-1.5 text-right font-medium ${tone(s.contrib)}`}>{pts(s.contrib)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="border-t border-gray-100">
            <MoverTable title="Unusual volume (vs 20-day average at this time of day)" rows={m!.unusual_volume} showRvol />
          </div>
        </>
      )}
    </Card>
  )
}

function Metric({ label, value, cls = 'text-gray-900' }: { label: string; value: string; cls?: string }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-gray-400">{label}</div>
      <div className={`tnum text-base font-semibold ${cls}`}>{value}</div>
    </div>
  )
}

function MoverTable({ title, rows, showRvol = false }: { title: string; rows: MoverRow[]; showRvol?: boolean }) {
  return (
    <div className="border-t border-gray-100 first:border-t-0 lg:border-t-0 lg:[&:not(:first-child)]:border-l">
      <div className="px-4 py-2 text-xs font-semibold uppercase tracking-wide text-gray-500">{title}</div>
      {rows.length === 0 ? <div className="px-4 pb-3 text-xs text-gray-400">None</div> : (
        <table className="w-full text-sm">
          <tbody>
            {rows.map((r) => (
              <tr key={r.ticker} className="border-b border-gray-50">
                <td className="px-4 py-1.5">
                  <span className="font-semibold text-gray-900">{r.ticker}</span>{' '}
                  <span className="text-xs text-gray-400">{r.sector ?? ''}</span>
                </td>
                <td className="tnum px-3 py-1.5 text-right">{usd(r.price, 2)}</td>
                <td className={`tnum px-3 py-1.5 text-right ${tone(r.ret)}`}>{signedPct(r.ret, 2)}</td>
                {showRvol
                  ? <td className="tnum px-4 py-1.5 text-right font-medium text-gray-800">{r.rvol != null ? `${num(r.rvol, 1)}×` : '—'}</td>
                  : <td className={`tnum px-4 py-1.5 text-right font-medium ${tone(r.contrib)}`} title="percentage points of index return">{r.contrib != null ? pts(r.contrib) : '—'}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
