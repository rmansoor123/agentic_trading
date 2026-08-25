import { useEffect, useRef, useState } from 'react'
import { api, type IntradayStatus, type IntradayLead } from '../lib/api'
import { usd, num } from '../lib/format'
import { Card, PageHeader, Button, Badge, Empty } from '../components/ui'

type PriceMap = Record<string, { price: number; vwap: number | null; day_volume: number }>

const SIGNAL_TONE: Record<string, 'green' | 'red' | 'amber' | 'indigo' | 'gray'> = {
  orb: 'indigo', level: 'green', vwap: 'amber', volume: 'red',
}

const MAX_SYMBOLS = 50   // EODHD WebSocket: 50 symbols per connection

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
               : undefined }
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

/** Parse a free-text ticker list (comma/space/newline separated) → clean, deduped, capped. */
function parseTickers(text: string): string[] {
  const seen = new Set<string>()
  for (const raw of text.split(/[\s,]+/)) {
    const t = raw.trim().toUpperCase()
    if (t) seen.add(t)
  }
  return [...seen].slice(0, MAX_SYMBOLS)
}

export default function Live() {
  const [status, setStatus] = useState<IntradayStatus | null>(null)
  const [addText, setAddText] = useState('')
  const [prices, setPrices] = useState<PriceMap>({})
  const [leads, setLeads] = useState<IntradayLead[]>([])
  const esRef = useRef<EventSource | null>(null)

  const refreshStatus = () => api.intradayStatus().then(setStatus).catch(() => {})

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
  }, [])

  useEffect(() => () => { esRef.current?.close(); esRef.current = null }, [])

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
    const wl = undefined   // watchlist comes from the liquidity gate, not the UI
    const st = await api.intradayStart('live', wl)   // live feed only — replay is test-only
    setStatus(st); setPrices(st.prices || {}); openStream()
  }
  async function purge() {
    if (!window.confirm("Purge today's intraday cache? (Leads are kept.)")) return
    await api.intradayPurge(); refreshStatus()
  }

  async function addTickers() {
    const ts = parseTickers(addText)
    if (!ts.length) return
    if (watchlist.length + ts.length > MAX_SYMBOLS) {
      window.alert(`Watchlist is capped at ${MAX_SYMBOLS} symbols (EODHD per-connection limit).`)
      return
    }
    await api.intradaySetWatchlist(ts, [])
    setAddText(''); refreshStatus()
  }
  async function removeTicker(t: string) {
    await api.intradaySetWatchlist([], [t]); refreshStatus()
  }

  const running = status?.running
  const watchlist = status?.watchlist ?? []
  const line = statusLine(status ?? null, leads.length)

  return (
    <div>
      <PageHeader title="Live" subtitle="Real-time intraday signals on the most liquid names">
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
          <div className="flex items-center justify-between border-b border-gray-100 px-4 py-3 text-sm font-semibold text-gray-700">
            <span>Watchlist {watchlist.length ? <span className="text-gray-400">({watchlist.length})</span> : null}</span>
            {running && (
              <div className="flex items-center gap-2">
                <input
                  value={addText}
                  onChange={(e) => setAddText(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter') addTickers() }}
                  placeholder="add ticker"
                  className="w-28 rounded-md border border-gray-300 px-2 py-1 text-xs uppercase focus:border-indigo-500 focus:outline-none"
                />
                <button onClick={addTickers} className="rounded-md bg-indigo-600 px-2 py-1 text-xs font-medium text-white hover:bg-indigo-700">+</button>
              </div>
            )}
          </div>
          {watchlist.length === 0 ? (
            <Empty message="The watchlist loads when you connect — the 25 most liquid common stocks." />
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
                  <th className="px-4 py-2 font-medium">Ticker</th>
                  <th className="px-4 py-2 text-right font-medium">Price</th>
                  <th className="px-4 py-2 text-right font-medium">VWAP</th>
                  <th className="px-4 py-2 text-right font-medium">Day Vol</th>
                  {running && <th className="px-2 py-2"></th>}
                </tr>
              </thead>
              <tbody>
                {watchlist.map((t) => {
                  const p = prices[t]
                  return (
                    <tr key={t} className="border-b border-gray-50">
                      <td className="px-4 py-2 font-semibold text-gray-900">{t}</td>
                      <td className="tnum px-4 py-2 text-right">{p ? usd(p.price, 2) : '—'}</td>
                      <td className="tnum px-4 py-2 text-right text-gray-500">{p?.vwap ? usd(p.vwap, 2) : '—'}</td>
                      <td className="tnum px-4 py-2 text-right text-gray-500">{p ? num(p.day_volume, 0) : '—'}</td>
                      {running && (
                        <td className="px-2 py-2 text-right">
                          <button onClick={() => removeTicker(t)} title="remove"
                            className="text-gray-300 hover:text-red-500">✕</button>
                        </td>
                      )}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
          <div className="border-t border-gray-100 px-4 py-3">
            <Button variant="secondary" onClick={purge}>Purge today's intraday cache</Button>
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

    </div>
  )
}
