import type { Country, CountryEvent, FxPair, FxSummary, MorningResponse } from '../lib/api'
import { pct, tone } from '../lib/macro'
import { Badge, Card } from './ui'

function when(iso: string, time = false): string {
  return new Date(iso).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', month: 'short', day: 'numeric', ...(time ? { hour: 'numeric', minute: '2-digit' } : {}) })
}

function Missing({ title }: { title: string }) {
  return <Card className="p-4 text-sm text-gray-500"><span className="font-semibold text-gray-800">{title}</span>: not available yet. It is retried every 5 minutes until the open.</Card>
}

function Sentence({ s, span }: { s?: FxSummary; span: string }) {
  if (!s) return null
  return (
    <p className="text-sm text-gray-700">
      <span className="font-medium">{span}:</span> the dollar gained 1%+ on {s.dollar_up} of {s.of} currencies and lost 1%+ on {s.dollar_down}.
      Strongest against it: {s.best} ({pct(s.best_move)}). Weakest: {s.worst} ({pct(s.worst_move)}).
    </p>
  )
}

const GROUPS: [FxPair['group'], string][] = [['Major', 'Major pairs'], ['Emerging', 'Emerging-market pairs'], ['Cross', 'Pairs without the dollar']]

export function FxPanel({ fx }: { fx: MorningResponse['fx'] }) {
  if (!fx) return <Missing title="Currencies" />
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold text-gray-900">Currencies</h3>
        <span className={`text-xs ${fx.failed_at ? 'text-amber-700' : 'text-gray-400'}`}>{fx.failed_at ? 'refresh failed, from ' : ''}{when(fx.generated_at, true)} PT</span>
      </div>
      <div className="mt-2 space-y-1"><Sentence s={fx.summary.month} span="Past month" /><Sentence s={fx.summary.quarter} span="Past 3 months" /></div>
      <div className="mt-3 overflow-x-auto">
        <table className="tnum w-full min-w-[640px] text-sm">
          <thead><tr className="text-right text-xs text-gray-400">
            <th className="py-1 text-left font-medium">Pair</th><th className="font-medium">Price</th><th className="font-medium">1 day</th><th className="font-medium">1 week</th>
            <th className="font-medium">1 month</th><th className="font-medium">3 months</th><th className="font-medium">vs 200-day</th><th className="pl-6 text-left font-medium">Over the month</th>
          </tr></thead>
          {GROUPS.map(([g, title]) => (
            <tbody key={g}>
              <tr><th colSpan={8} scope="colgroup" className="pb-1 pt-3 text-left text-xs font-semibold text-gray-600">{title}</th></tr>
              {fx.pairs.filter((p) => p.group === g).map((p) => (
                <tr key={p.code} className="border-t border-gray-100 text-right">
                  <td className="py-1 text-left font-medium text-gray-800">{p.pair}</td>
                  <td className="text-gray-700">{p.price.toFixed(p.price >= 20 ? 2 : 4)}</td>
                  {[p.day, p.week, p.month, p.quarter, p.vs_200].map((v, i) => <td key={i} className={tone(v)}>{pct(v)}</td>)}
                  <td className="pl-6 text-left text-gray-600">{p.reading}</td>
                </tr>
              ))}
            </tbody>
          ))}
        </table>
      </div>
      <p className="mt-2 text-xs text-gray-400">A pair rises when the currency named first gains. A strong dollar usually hurts emerging markets, commodities and US exporters. AUD/JPY tends to rise when investors take risk.</p>
    </Card>
  )
}

function num(v: number | null, unit: string): string {
  if (v == null) return '—'
  return `${v.toLocaleString('en-US', { maximumFractionDigits: 2 })}${unit === '%' ? '%' : unit ? ` ${unit}` : ''}`
}

function Event({ e }: { e: CountryEvent }) {
  return (
    <li className="text-xs text-gray-600">
      <span className="tnum text-gray-400">{when(e.at, true)}</span> <span className={e.high ? 'font-semibold text-gray-900' : ''}>{e.event}</span>{' '}
      <span className="tnum text-gray-500">{e.actual != null && <b className="text-gray-800">{num(e.actual, e.unit)} </b>}({[e.estimate != null && `expected ${num(e.estimate, e.unit)}`, e.previous != null && `before ${num(e.previous, e.unit)}`].filter(Boolean).join(', ') || 'no forecast'})</span>
    </li>
  )
}

/** The country's currency against the dollar over a month (+ = it gained). */
function currency(c: Country, pairs: FxPair[]): number | null {
  const v = pairs.find((p) => p.code === c.pair)?.month
  if (v == null || !c.pair) return null
  return c.pair.endsWith('USD') ? v : 1 / (1 + v) - 1
}

function CountryCard({ c, pairs }: { c: Country; pairs: FxPair[] }) {
  const cur = currency(c, pairs)
  const released = c.calendar?.released ?? [], next = c.calendar?.next ?? []
  return (
    <Card className="p-4">
      <h4 className="text-sm font-semibold text-gray-900">{c.name}</h4>
      {c.stocks && (
        <div className="tnum mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-500">
          <span>Stocks: 1 week <b className={tone(c.stocks.week)}>{pct(c.stocks.week)}</b></span>
          <span>1 month <b className={tone(c.stocks.month)}>{pct(c.stocks.month)}</b></span>
          <span>3 months <b className={tone(c.stocks.quarter)}>{pct(c.stocks.quarter)}</b></span>
          {cur != null && <span>Currency vs dollar, 1 month <b className={tone(cur)}>{pct(cur)}</b></span>}
        </div>
      )}
      {c.news.length === 0 ? <p className="mt-3 text-sm text-gray-400">No economic headlines in the past 4 days</p> : (
        <ul className="mt-3 space-y-2">
          {c.news.map((n) => (
            <li key={n.link} className="text-sm leading-snug">
              <a href={n.link} target="_blank" rel="noopener noreferrer" className="text-gray-900 hover:text-indigo-700 hover:underline">{n.title}</a>
              <span className="ml-1.5 whitespace-nowrap text-xs text-gray-400">{n.source}, {when(n.at)}</span>
            </li>
          ))}
        </ul>
      )}
      {released.length > 0 && <><div className="mt-3 text-xs font-semibold text-gray-600">Just released</div><ul className="mt-1 space-y-1">{released.map((e) => <Event key={e.at + e.event} e={e} />)}</ul></>}
      {next.length > 0 && <><div className="mt-3 text-xs font-semibold text-gray-600">Due this week</div><ul className="mt-1 space-y-1">{next.map((e) => <Event key={e.at + e.event} e={e} />)}</ul></>}
    </Card>
  )
}

export function CountryPanel({ countries, fx }: { countries: MorningResponse['countries']; fx: MorningResponse['fx'] }) {
  if (!countries) return <Missing title="Country by country" />
  return (
    <section>
      <div className="mb-3 mt-6 flex flex-wrap items-baseline gap-x-3">
        <h3 className="text-base font-semibold text-gray-900">Country by country</h3>
        <span className="text-xs text-gray-400">Stocks are US-listed funds, in dollars, at the {countries.last_session} close. Times are PT.</span>
        {countries.failed_at && <Badge tone="amber">refresh failed, from {when(countries.generated_at, true)} PT</Badge>}
      </div>
      <div className="grid items-start gap-4 md:grid-cols-2 xl:grid-cols-3">
        {countries.countries.map((c) => <CountryCard key={c.code} c={c} pairs={fx?.pairs ?? []} />)}
      </div>
    </section>
  )
}
