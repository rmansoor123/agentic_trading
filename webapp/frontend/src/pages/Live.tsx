import { useEffect, useRef, useState } from 'react'
import { api, type IntradayStatus, type IntradayLead } from '../lib/api'
import { usd, num } from '../lib/format'
import { Card, PageHeader, Button, Badge, Empty } from '../components/ui'

type PriceMap = Record<string, { price: number; vwap: number | null; day_volume: number }>

const SIGNAL_TONE: Record<string, 'green' | 'red' | 'amber' | 'indigo' | 'gray'> = {
  orb: 'indigo', level: 'green', vwap: 'amber', volume: 'red',
}

const MAX_SYMBOLS = 50   // EODHD WebSocket: 50 symbols per connection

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
  const [source, setSource] = useState<'replay' | 'live'>('replay')
  const [mode, setMode] = useState<'screener' | 'custom'>('screener')
  const [customText, setCustomText] = useState('')
  const [addText, setAddText] = useState('')
  const [prices, setPrices] = useState<PriceMap>({})
  const [leads, setLeads] = useState<IntradayLead[]>([])
  const esRef = useRef<EventSource | null>(null)

  const refreshStatus = () => api.intradayStatus().then(setStatus).catch(() => {})
  useEffect(() => { refreshStatus() }, [])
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
    let wl: string[] | undefined
    if (mode === 'custom') {
      wl = parseTickers(customText)
      if (wl.length === 0) { window.alert('Enter at least one ticker (e.g. AAPL, MSFT, NVDA).'); return }
    }
    const st = await api.intradayStart(source, wl)
    setStatus(st); setPrices(st.prices || {}); openStream()
  }
  async function stop() { setStatus(await api.intradayStop()); closeStream() }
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

  return (
    <div>
      <PageHeader title="Live" subtitle="Real-time intraday leads on a watchlist — from the screener or your own list">
        {!running && (
          <select value={mode} onChange={(e) => setMode(e.target.value as 'screener' | 'custom')}
            className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700">
            <option value="screener">From screener</option>
            <option value="custom">Custom list</option>
          </select>
        )}
        <select value={source} onChange={(e) => setSource(e.target.value as 'replay' | 'live')}
          disabled={running} className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700">
          <option value="replay">Replay</option>
          <option value="live">Live</option>
        </select>
        {running
          ? <Button variant="secondary" onClick={stop}>Stop</Button>
          : <Button onClick={start}>Start</Button>}
        <Badge tone={running ? 'green' : 'gray'}>{running ? `streaming · ${status?.source}` : 'stopped'}</Badge>
      </PageHeader>

      {!running && mode === 'custom' && (
        <div className="mb-6">
          <label className="mb-1 block text-xs font-medium text-gray-500">
            Tickers to stream (comma or space separated · up to {MAX_SYMBOLS})
          </label>
          <input
            value={customText}
            onChange={(e) => setCustomText(e.target.value)}
            placeholder="AAPL, MSFT, NVDA, TSLA"
            className="w-full rounded-lg border border-gray-300 px-4 py-2 text-sm uppercase focus:border-indigo-500 focus:outline-none"
          />
        </div>
      )}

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
            <Empty message="Start streaming to seed the watchlist (from the screener, or your custom list)." />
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

      {source === 'live' && !running && (
        <p className="mt-4 text-xs text-amber-700">
          Live mode streams during US hours incl. pre/post-market (4 am–8 pm ET). Off-hours, use Replay.
          Note: in live mode, tickers added mid-stream re-subscribe on the next Start.
        </p>
      )}
    </div>
  )
}
