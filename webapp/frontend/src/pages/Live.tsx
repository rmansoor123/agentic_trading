import { useEffect, useRef, useState } from 'react'
import { api, type IntradayStatus, type IntradayLead } from '../lib/api'
import { usd, num } from '../lib/format'
import { Card, PageHeader, Button, Badge, Empty } from '../components/ui'

type PriceMap = Record<string, { price: number; vwap: number | null; day_volume: number }>

const SIGNAL_TONE: Record<string, 'green' | 'red' | 'amber' | 'indigo' | 'gray'> = {
  orb: 'indigo', level: 'green', vwap: 'amber', volume: 'red',
}

export default function Live() {
  const [status, setStatus] = useState<IntradayStatus | null>(null)
  const [source, setSource] = useState<'replay' | 'live'>('replay')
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
    const st = await api.intradayStart(source)
    setStatus(st); setPrices(st.prices || {}); openStream()
  }
  async function stop() { setStatus(await api.intradayStop()); closeStream() }
  async function purge() {
    if (!window.confirm("Purge today's intraday cache? (Leads are kept.)")) return
    await api.intradayPurge(); refreshStatus()
  }

  const running = status?.running
  const watchlist = status?.watchlist ?? []

  return (
    <div>
      <PageHeader title="Live" subtitle="Real-time intraday leads on the daily watchlist">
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_1.2fr]">
        <Card className="overflow-hidden">
          <div className="border-b border-gray-100 px-4 py-3 text-sm font-semibold text-gray-700">
            Watchlist {watchlist.length ? <span className="text-gray-400">({watchlist.length})</span> : null}
          </div>
          {watchlist.length === 0 ? (
            <Empty message="Start streaming to seed the watchlist from today's screener." />
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
                  <th className="px-4 py-2 font-medium">Ticker</th>
                  <th className="px-4 py-2 text-right font-medium">Price</th>
                  <th className="px-4 py-2 text-right font-medium">VWAP</th>
                  <th className="px-4 py-2 text-right font-medium">Day Vol</th>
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
          Live mode streams only during US market hours (9:30–4 ET). Off-hours, use Replay.
        </p>
      )}
    </div>
  )
}
