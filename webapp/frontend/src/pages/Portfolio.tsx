import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from '../components/ui'
import { api, type RkIndex, type RkKind, type RkVersion } from '../lib/api'
import { tone } from '../lib/macro'
import { useAsync } from '../lib/useAsync'

const one = (v: number | null | undefined) => (v == null ? '—' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`)
const plain = (v: number) => `${(v * 100).toFixed(1)}%`
const usd = (v: number) => (v >= 1e9 ? `$${v / 1e9}B` : `$${v / 1e6}M`)
const day = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
const KINDS: RkKind[] = ['index', 'momentum', 'worst']
const BAND: Record<string, string> = { 'RK-LRG': 'Large companies', 'RK-MID': 'Mid-size companies', 'RK-SML': 'Small companies' }

function Pick<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="group" aria-label={label} className="flex rounded-lg border border-gray-200 p-0.5 text-sm">
      {options.map(([k, text]) => <button key={k} type="button" aria-pressed={value === k} onClick={() => onChange(k)} className={`rounded-md px-3 py-1 ${value === k ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-gray-600 hover:bg-gray-50'}`}>{text}</button>)}
    </div>
  )
}

function Overview({ rows, kind, chosen, onChoose }: { rows: RkIndex[]; kind: RkKind; chosen: string; onChoose: (id: string) => void }) {
  return (
    <div className="mt-3 overflow-x-auto"><table className="tnum w-full min-w-[900px] text-[13px]">
      <thead className="text-xs text-gray-500">
        <tr><th /><th colSpan={3} className="px-2 text-center font-medium">A year, since 2009</th><th colSpan={2} className="px-2 text-center font-medium">This year</th><th colSpan={2} className="px-2 text-center font-medium">Live record</th><th colSpan={2} /></tr>
        <tr className="text-right"><th className="text-left font-medium">Index</th><th className="px-2 font-medium">Index</th><th className="px-2 font-medium">Fund</th><th className="px-2 font-medium">Gap</th><th className="px-2 font-medium">Index</th><th className="px-2 font-medium">Fund</th><th className="px-2 font-medium">Index</th><th className="px-2 font-medium">Fund</th><th className="px-2 font-medium">Years ahead</th><th className="px-2 font-medium">Deepest fall</th></tr>
      </thead>
      <tbody>{rows.map((r) => {
        const v = r.versions[kind]
        return (
          <tr key={r.id} className={`border-t border-gray-100 text-right ${r.id === chosen ? 'bg-indigo-50' : ''}`}>
            <td className="py-1.5 text-left"><button type="button" aria-pressed={r.id === chosen} onClick={() => onChoose(r.id)} className="font-semibold text-indigo-700 hover:underline">{r.id}</button> <span className="text-xs text-gray-400">vs {r.fund}</span>{r.flattered && <span className="ml-2"><Badge tone="amber">history too good</Badge></span>}</td>
            <td className="px-2 text-gray-900">{one(v.annual)}</td><td className="px-2 text-gray-500">{one(v.fund_annual)}</td><td className={`px-2 font-medium ${tone(v.annual - v.fund_annual)}`}>{one(v.annual - v.fund_annual)}</td>
            <td className={`px-2 ${tone(v.ytd.ret)}`}>{one(v.ytd.ret)}</td><td className="px-2 text-gray-500">{one(v.ytd.fund)}</td><td className={`px-2 ${tone(v.live.ret)}`}>{one(v.live.ret)}</td><td className="px-2 text-gray-500">{one(v.live.fund)}</td>
            <td className="px-2 text-gray-700">{v.years_ahead} of {v.years_counted}</td><td className="px-2 text-gray-700">{one(v.fall)}</td>
          </tr>
        )
      })}</tbody>
    </table></div>
  )
}

function Growth({ v, fund, id, name }: { v: RkVersion; fund: Record<string, number>; id: string; name: string }) {
  const rows = Object.keys(v.curve).map((m) => ({ month: m, a: v.curve[m], b: fund[m] }))
  const high = Math.max(...rows.map((r) => Math.max(r.a, r.b)))
  return (
    <div className="h-96"><ResponsiveContainer width="100%" height="100%">
      <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="#f3f4f6" vertical={false} />
        <XAxis dataKey="month" tickFormatter={(m: string) => m.slice(0, 4)} interval={23} tick={{ fontSize: 11, fill: '#6b7280' }} tickLine={false} />
        <YAxis scale="log" domain={['auto', 'auto']} ticks={[100, 200, 400, 800, 1600, 3200].filter((x) => x <= high)} tickFormatter={(x: number) => `$${x.toLocaleString('en-US')}`} tick={{ fontSize: 11, fill: '#6b7280' }} width={56} tickLine={false} axisLine={false} />
        <Tooltip formatter={(x) => `$${Math.round(Number(x)).toLocaleString('en-US')}`} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Line dataKey="a" name={id} stroke="#4f46e5" strokeWidth={2} dot={false} isAnimationActive={false} /><Line dataKey="b" name={name} stroke="#9ca3af" strokeWidth={2} dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer></div>
  )
}

function Holdings({ v, limit }: { v: RkVersion; limit?: number }) {
  return (
    <div className="overflow-x-auto"><table className="tnum mt-2 w-full text-[13px]">
      <thead><tr className="text-right text-xs text-gray-500"><th className="text-left font-medium">Stock</th><th className="px-2 text-left font-medium">Sector</th><th className="px-2 font-medium">Weight</th><th className="px-2 font-medium" title="Return since it was last chosen">Return</th></tr></thead>
      <tbody>{v.members.slice(0, limit).map((m) => (
        <tr key={m.ticker} className="border-t border-gray-100 text-right">
          <td className="max-w-48 truncate py-1 text-left"><Link to={`/research?ticker=${m.ticker}`} className="font-semibold text-indigo-700 hover:underline">{m.ticker}</Link> <span className="text-gray-500">{m.name}</span>{m.new && <span className="ml-1.5"><Badge tone="green">new</Badge></span>}</td>
          <td className="whitespace-nowrap px-2 text-left text-xs text-gray-500">{m.sector}</td><td className="px-2 text-gray-900">{plain(m.weight)}</td><td className={`px-2 ${tone(m.since)}`}>{one(m.since)}</td>
        </tr>
      ))}</tbody>
    </table></div>
  )
}

function Sectors({ v }: { v: RkVersion }) {
  const by = new Map<string, number>()
  v.members.forEach((m) => by.set(m.sector, (by.get(m.sector) ?? 0) + m.weight))
  const rows = [...by].sort((a, b) => b[1] - a[1])
  return (
    <ul className="tnum mt-2 space-y-1.5 text-[13px]">{rows.map(([s, w]) => (
      <li key={s} className="grid grid-cols-[10rem_1fr_3rem] items-center gap-2"><span className="truncate text-gray-700">{s}</span><span className="h-2 rounded bg-gray-100"><span className="block h-2 rounded bg-indigo-500" style={{ width: `${(w / rows[0][1]) * 100}%` }} /></span><span className="text-right text-gray-600">{Math.round(w * 100)}%</span></li>
    ))}</ul>
  )
}

export default function Portfolio() {
  const { data: d, loading, error } = useAsync(() => api.portfolio(), [])
  const [id, setId] = useState('RK-LRG-27')
  const [kind, setKind] = useState<RkKind>('index')
  const [all, setAll] = useState(false)
  if (loading) return <Spinner label="Loading portfolios…" />
  if (error) return <ErrorBanner message={error} />
  const header = <PageHeader title="Portfolio management" subtitle="Your RK indices: how each has done, what it holds now, and a live record from here on." />
  if (!d?.available) return <div>{header}<Card className="p-4"><p className="text-sm text-gray-500">Not built yet. The next nightly run builds it.</p></Card></div>
  const x = d.indexes.find((r) => r.id === id)!
  const v = x.versions[kind]
  const short = x.versions.worst
  const passed = d.indexes.flatMap((r) => KINDS.map((k) => r.versions[k].passed)).filter(Boolean).length
  return (
    <div className="space-y-4">
      {header}
      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-semibold text-gray-900">All nine indices</h2><Badge tone={passed ? 'green' : 'amber'}>{passed ? `${passed} proven` : 'none proven yet'}</Badge></div>
          <Pick label="Version" value={kind} options={KINDS.map((k) => [k, d.versions[k]])} onChange={setKind} />
        </div>
        <p className="mt-2 text-sm text-gray-700">Click an index to see inside it. Everything up to {day(d.live_from)} is a test on past data. {d.as_of > d.live_from ? 'The live record covers the days since, and it is the fair judge.' : 'The live record starts with the next trading day, and it is the fair judge.'}</p>
        <Overview rows={d.indexes} kind={kind} chosen={id} onChoose={setId} />
        <p className="mt-3 text-xs text-gray-500">"History too good": the small companies we could choose from already ran well ahead of IWM, so the past returns of RK-SML overstate what you could have earned. Returns include dividends and are before trading costs.</p>
      </Card>

      <Card className="p-5">
        <div className="flex flex-wrap items-baseline gap-x-3"><h3 className="text-lg font-semibold text-gray-900">{x.id}</h3><span className="text-sm text-gray-500">{BAND[x.band]}, {x.high ? `${usd(x.low)} to ${usd(x.high)}` : `${usd(x.low)} and up`}. {d.versions[kind]}.</span></div>
        <div className="mt-3 grid gap-6 lg:grid-cols-[3fr_2fr]">
          <div className="min-w-0"><h4 className="text-sm font-semibold text-gray-900">Growth of $100 since 2009</h4><Growth v={v} fund={d.funds[x.fund]} id={x.id} name={x.fund} /></div>
          <div className="min-w-0"><h4 className="text-sm font-semibold text-gray-900">Year by year</h4>
            <table className="tnum mt-2 w-full text-[13px]"><thead><tr className="text-right text-xs text-gray-500"><th className="text-left font-medium">Year</th><th className="px-2 font-medium">{x.id}</th><th className="px-2 font-medium">{x.fund}</th><th className="px-2 font-medium">Gap</th></tr></thead>
              <tbody>{[...v.years].reverse().map((y) => <tr key={y.year} className="border-t border-gray-100 text-right"><td className="py-0.5 text-left text-gray-700">{y.year}</td><td className="px-2 text-gray-900">{one(y.ret)}</td><td className="px-2 text-gray-500">{one(y.fund)}</td><td className={`px-2 ${tone(y.ret! - y.fund!)}`}>{one(y.ret! - y.fund!)}</td></tr>)}</tbody></table>
          </div>
        </div>
      </Card>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card className="p-5">
          <h3 className="text-base font-semibold text-gray-900">{kind === 'worst' ? 'Short side: lowest scores' : 'What it holds'}</h3>
          <p className="mt-1 text-xs text-gray-500">{v.members.length} stocks chosen at the close of {day(d.decided)}, held until the month ends. Returns are since then, to {day(d.as_of)}.{v.left.length > 0 && ` Dropped then: ${v.left.slice(0, 12).join(', ')}${v.left.length > 12 ? ` and ${v.left.length - 12} more` : ''}.`}</p>
          <Holdings v={v} limit={all ? undefined : 27} />
          {v.members.length > 27 && <button type="button" onClick={() => setAll(!all)} className="mt-3 text-sm font-medium text-indigo-700 hover:underline">{all ? 'Show the largest 27' : `Show all ${v.members.length}`}</button>}
        </Card>
        <div className="space-y-4">
          <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">By sector</h3><Sectors v={v} /></Card>
          {kind !== 'worst' && (
            <Card className="p-5">
              <h3 className="text-base font-semibold text-gray-900">Short side: lowest scores</h3>
              <p className="mt-1 text-xs text-gray-500">The {x.stocks} lowest-scoring stocks from the same companies. As a group they {short.annual < x.versions.index.annual ? 'lagged the index' : 'kept up with the index'} but still rose {plain(short.annual)} a year, so each short needs its own reason.</p>
              <Holdings v={short} limit={15} />
            </Card>
          )}
          <Card className="p-5"><h3 className="text-base font-semibold text-gray-900">How stocks are chosen</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-gray-700"><li>Four equal parts: quality, value, growth and momentum, each ranked within the stock's sector.</li><li>Sectors get seats by their market value. Larger companies weigh more, up to about 10% each when chosen.</li><li>Chosen again at each month's last close. A holding stays until it falls well down its sector's ranking.</li></ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
