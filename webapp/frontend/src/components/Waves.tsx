import { Fragment, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Band, type WaveGroup, type WaveStock, type WavesResponse } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct } from '../lib/format'
import { Badge, Card, Spinner, ErrorBanner, Empty } from './ui'
import { Spark } from './StockBits'

const BANDS: [Band, string, string, string][] = [['short', 'Short', '5–10 days', 'Momentum trader'], ['swing', 'Swing', '13–20 days', 'Swing trader'], ['medium', 'Medium', '27–60 days', 'Wave trader'], ['long', 'Long', '80–250 days', 'Position trader'], ['structural', 'Structural', '400–750 days', 'Investor']]
const STAGES: [string, string][] = [
  ['Preparing', 'In a long wave, unusually quiet for a month, and close to its high (or low)'], ['Forming', 'A short or swing wave has begun, with nothing longer yet'], ['Igniting', 'A first short wave on heavy volume'],
  ['Next wave', 'Had a medium wave, rested, and a new short wave has begun'], ['Emerging', 'A medium wave in its first ten days'], ['Expanding', 'A medium wave older than ten days'], ['Accelerating', 'A medium wave whose last ten days ran at twice its pace or more'],
  ['Pullback', 'A short wave against a long one'], ['Resting', 'A long wave with no shorter wave now'], ['Tiring', 'A long wave whose last month went the other way'], ['Ended', 'A medium or long wave stopped counting within the last 20 days'],
]
const VIEWS: Record<string, string[]> = { 'Before the wave': ['Preparing'], 'Just starting': ['Forming', 'Igniting', 'Next wave', 'Emerging'], 'Under way': ['Expanding', 'Accelerating'], 'Pausing': ['Pullback', 'Resting'], 'Fading or over': ['Tiring', 'Ended'] }
const day = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString('en-US', d.slice(0, 4) === String(new Date().getFullYear()) ? { month: 'short', day: 'numeric' } : { month: 'short', year: 'numeric' })
const pc = (v: number) => `${Math.round(v * 100)}%`
const main = (x: WaveStock) => (x.main ? x.bands[x.main] : undefined)
const DRIVER: Record<string, string> = { earnings: 'Earnings', industry: 'Its group', 'earnings and industry': 'Both', 'its own story': 'Itself', unclear: 'Unclear' }

function Chips({ x }: { x: WaveStock }) {
  return <span className="flex gap-1">{BANDS.map(([k, label]) => { const b = x.bands[k], w = b?.wave ?? 0
    return <span key={k} title={`${label}: ${w ? `wave ${w > 0 ? 'up' : 'down'}` : 'no wave'}`} aria-label={`${label} ${w ? (w > 0 ? 'up' : 'down') : 'none'}`} className={`w-5 rounded py-0.5 text-center text-xs font-medium ${w > 0 ? 'bg-emerald-600 text-white' : w < 0 ? 'bg-red-600 text-white' : 'bg-gray-100 text-gray-500'}`}>{w > 0 ? '▲' : w < 0 ? '▼' : '·'}</span> })}</span>
}

function Detail({ x, d }: { x: WaveStock; d: WavesResponse }) {
  const m = main(x), r = d.record.stages[`${x.way}|${x.stage}`], o = x.odds
  return (
    <div className="grid grid-cols-1 gap-5 bg-gray-50 px-5 py-4 text-sm text-gray-700 lg:grid-cols-2">
      <div>
        {m && x.start && <p>Since about {day(x.start)} it has moved <b className="tnum font-medium text-gray-900">{signedPct(m.ret ?? 0, 0)}</b> in {m.days} trading days. That is {signedPct(m.extra ?? 0, 0)} beyond what the S&amp;P explains, {Math.abs(m.z ?? 0).toFixed(1)} times its normal swing for that length.</p>}
        {x.parts && x.driver && <p className="tnum mt-2">What carried it: <b className="font-medium text-gray-900">{{ earnings: 'earnings', industry: 'its group', 'earnings and industry': 'earnings and its group together', 'its own story': 'its own story, not earnings or its group', unclear: 'unclear' }[x.driver]}</b>. Of {signedPct(x.parts.total, 0)} in all, earnings days made {signedPct(x.parts.earnings, 0)}; {x.parts.group ? <>the average {x.parts.group} stock moved {signedPct(x.parts.industry, 0)}</> : 'its group did not move this way'}.</p>}
        {x.eff != null && x.back != null && <p className="tnum mt-2">Smoothness {x.eff.toFixed(2)} (1 is a straight line). Worst setback inside the wave: {signedPct(x.back, 0)}.</p>}
        <p className="mt-2">{x.stage}: {STAGES.find((s) => s[0] === x.stage)?.[1].toLowerCase()}.</p>
        {x.held && <p className="mt-2 text-amber-800">The price has hardly moved for two weeks, most likely an agreed takeover.</p>}
        {x.chart && x.chart.length > 2 && <div className="mt-2"><Spark values={x.chart} tone={x.way > 0 ? '#047857' : '#dc2626'} /></div>}
      </div>
      <div>
        {o && <><p className="font-medium text-gray-900">The next {d.record.hold} trading days, from past outcomes for swings like these</p>
          <table className="tnum mt-1 w-full"><tbody>
            {([['Eight times in ten it ends between', `${signedPct(o.low, 0)} and ${signedPct(o.high, 0)}`], ['Middle outcome', signedPct(o.mid, 0)], ['Chance it rises', pc(o.gain)], ['Chance of +20% or more', pc(o.up20)], ['Chance of −10% or worse', pc(o.down10)]] as const).map(([k, v]) => <tr key={k} className="border-t border-gray-200"><td className="py-1 text-gray-600">{k}</td><td className="py-1 text-right font-medium text-gray-900">{v}</td></tr>)}
          </tbody></table></>}
        {r && <p className="tnum mt-2 text-xs text-gray-600">This stage since 2014: {r.n.toLocaleString()} cases, then {r.ret > 0 ? '+' : ''}{r.ret.toFixed(1)}% on average, {Math.abs(r.ex).toFixed(1)} points {r.ex >= 0 ? 'ahead of' : 'behind'} the average stock. Too small a difference to trade on alone.</p>}
      </div>
    </div>
  )
}

function Table({ rows, d }: { rows: WaveStock[]; d: WavesResponse }) {
  const [open, setOpen] = useState<string | null>(null), [more, setMore] = useState(40)
  return (
    <div className="overflow-x-auto"><table className="w-full min-w-[900px] text-sm">
      <thead><tr className="text-xs text-gray-500"><th className="py-2 pl-5 text-left font-medium">Name</th><th className="px-2 text-left font-medium">Stage</th><th className="px-2 text-left font-medium">Short to structural</th><th className="px-2 text-right font-medium">Began</th><th className="px-2 text-right font-medium">Days</th><th className="px-2 text-right font-medium">Move</th><th className="px-2 text-right font-medium">Beyond S&amp;P</th><th className="px-2 text-right font-medium">Strength</th><th className="px-2 text-left font-medium">Carried by</th><th className="py-2 pr-5 text-right font-medium">Next {d.record.hold} days</th></tr></thead>
      <tbody>{rows.slice(0, more).map((x) => { const m = main(x)
        return <Fragment key={x.t}><tr className="border-t border-gray-100">
          <td className="max-w-44 py-1.5 pl-5"><button aria-expanded={open === x.t} onClick={() => setOpen(open === x.t ? null : x.t)} className="font-semibold text-gray-900 hover:text-indigo-700">{x.t}</button> <span className="tnum text-xs text-gray-500">{usd(x.p, 2)}</span><div className="truncate text-xs text-gray-500" title={x.n}>{x.n}</div></td>
          <td className="px-2"><Badge tone={x.way > 0 ? 'green' : 'red'}>{x.stage}</Badge></td><td className="px-2"><Chips x={x} /></td>
          <td className="tnum whitespace-nowrap px-2 text-right">{x.start ? day(x.start) : '—'}</td><td className="tnum px-2 text-right">{m?.days ?? '—'}</td><td className={`tnum px-2 text-right font-medium ${x.way > 0 ? 'text-emerald-700' : 'text-red-700'}`}>{m?.ret != null ? signedPct(m.ret, 0) : '—'}</td><td className="tnum px-2 text-right">{m?.extra != null ? signedPct(m.extra, 0) : '—'}</td><td className="tnum px-2 text-right">{m?.z != null ? Math.abs(m.z).toFixed(1) : '—'}</td>
          <td className="px-2 text-gray-600">{x.driver ? DRIVER[x.driver] : '—'}</td><td className="tnum whitespace-nowrap py-1.5 pr-5 text-right text-gray-600">{x.odds ? `${signedPct(x.odds.low, 0)} to ${signedPct(x.odds.high, 0)}` : '—'}</td></tr>
          {open === x.t && <tr><td colSpan={10} className="p-0"><Detail x={x} d={d} /><p className="bg-gray-50 px-5 pb-3 text-sm"><Link to={`/research?ticker=${x.t}`} className="font-medium text-indigo-700">Open research on {x.t}</Link></p></td></tr>}</Fragment> })}</tbody>
    </table>{rows.length > more && <button onClick={() => setMore(more + 60)} className="px-5 py-3 text-sm font-medium text-indigo-700">Show more ({rows.length - more} left)</button>}
      {!rows.length && <p className="px-5 py-4 text-sm text-gray-600">None today.</p>}</div>
  )
}

function Groups({ d, band, pick, picked }: { d: WavesResponse; band: Band; pick: (g: WaveGroup) => void; picked: WaveGroup | null }) {
  const side = (s: 'up' | 'down') => [...d.groups].filter((g) => g.bands[band][s] > 0).sort((a, b) => b.bands[band][s] - a.bands[band][s] || b.n - a.n).slice(0, 8)
  return <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">{(['up', 'down'] as const).map((s) => (
    <Card key={s} className="p-5"><h2 className="text-base font-semibold text-gray-900">Groups with the most stocks in a wave {s}</h2>
      <table className="mt-2 w-full text-sm"><thead><tr className="text-xs text-gray-500"><th className="pb-1 text-left font-medium">Group</th><th className="pb-1 text-right font-medium">Stocks</th><th className="pb-1 text-right font-medium">A month ago</th><th className="pb-1 text-right font-medium">Now</th></tr></thead>
        <tbody>{side(s).map((g) => { const now = g.bands[band][s], was = g.bands[band][`${s}_before`]
          return <tr key={g.kind + g.name} className={`border-t border-gray-100 ${picked === g ? 'bg-indigo-50' : ''}`}><td className="py-1.5"><button onClick={() => pick(g)} className="text-left font-medium text-gray-900 hover:text-indigo-700">{g.name}</button></td><td className="tnum text-right text-gray-600">{g.n}</td><td className="tnum text-right text-gray-600">{pc(was)}</td><td className={`tnum text-right font-semibold ${s === 'up' ? 'text-emerald-700' : 'text-red-700'}`}>{pc(now)}</td></tr> })}</tbody></table></Card>))}</div>
}

export function Waves() {
  const { data: d, loading, error } = useAsync(() => api.waves(), [])
  const [way, setWay] = useState<1 | -1>(1), [view, setView] = useState('Just starting'), [band, setBand] = useState<Band>('medium'), [group, setGroup] = useState<WaveGroup | null>(null), [find, setFind] = useState('')
  const rows = useMemo(() => {
    if (!d?.available) return []
    const q = find.trim().toUpperCase()
    return d.stocks.filter((x) => (q ? x.t.startsWith(q) || x.n.toUpperCase().includes(q) : group ? group.members.includes(x.t) && x.way === way && x.stage !== 'Ended' : x.way === way && !x.held && VIEWS[view].includes(x.stage ?? '')))
      .sort((a, b) => Math.abs(main(b)?.z ?? 0) - Math.abs(main(a)?.z ?? 0))
  }, [d, way, view, group, find])
  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={String(error)} />
  if (!d?.available) return <Empty message="Built after the next evening run." />
  const select = 'rounded-md border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-900'
  const n = (s: string) => d.stocks.filter((x) => x.way === way && !x.held && VIEWS[s].includes(x.stage ?? '')).length
  return (
    <div className="space-y-5">
      <Card className="p-5 text-sm text-gray-700">
        <p><b className="font-semibold text-gray-900">A wave</b> is a move that is large for that stock, not just large. We take out what the S&amp;P explains, then compare the rest with the stock's own normal swing. It counts from 2 times normal, and only when the path was fairly direct.</p>
        <details className="mt-2"><summary className="cursor-pointer font-medium text-indigo-700">Lengths and stages</summary>
          <table className="mt-2 w-full max-w-xl"><tbody>{BANDS.map(([k, a, b, c]) => <tr key={k} className="border-t border-gray-100"><td className="py-1 font-medium text-gray-900">{a}</td><td className="tnum py-1">{b}</td><td className="py-1 text-gray-600">{c}</td></tr>)}</tbody></table>
          <p className="mt-1 text-xs text-gray-600">Waves of minutes and hours need one-minute prices for the whole market, which we do not have.</p>
          <dl className="mt-3 grid grid-cols-1 gap-x-4 gap-y-1 md:grid-cols-[8rem_1fr]">{STAGES.map(([k, v]) => <div key={k} className="contents"><dt className="font-medium text-gray-900">{k}</dt><dd>{v}.</dd></div>)}</dl></details>
        <p className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-amber-900">This is a map, not a list of trades. Since 2014 no stage beat the average stock reliably enough to trade on alone. The last column is the range eight in ten outcomes should fall in; it held for {pc(d.record.checked.inside)} of them in {d.record.checked.on} (80% was the aim). The wildest stocks fell 10% more often than stated.</p>
      </Card>
      <label className="block text-sm text-gray-600">Length for the groups below<br /><select className={select} value={band} onChange={(e) => { setBand(e.target.value as Band); setGroup(null) }}>{BANDS.map(([k, a, b]) => <option key={k} value={k}>{a}, {b}</option>)}</select></label>
      <Groups d={d} band={band} picked={group} pick={(g) => { setFind(''); setGroup(group === g ? null : g); setWay(g.bands[band].up >= g.bands[band].down ? 1 : -1) }} />
      <Card className="pt-4">
        <div className="flex flex-wrap items-end gap-3 px-5 pb-3 text-sm">
          <label className="text-gray-600">Direction<br /><select className={select} value={way} onChange={(e) => setWay(Number(e.target.value) as 1 | -1)}><option value={1}>Up</option><option value={-1}>Down</option></select></label>
          <label className="text-gray-600">Find a stock<br /><input className={select} value={find} onChange={(e) => setFind(e.target.value)} placeholder="PANW" /></label>
          {!group && !find && <div className="flex flex-wrap gap-1">{Object.keys(VIEWS).map((s) => <button key={s} aria-pressed={view === s} onClick={() => setView(s)} className={`rounded-md px-3 py-1.5 font-medium ${view === s ? 'bg-indigo-50 text-indigo-700' : 'text-gray-600 hover:bg-gray-100'}`}>{s} ({n(s)})</button>)}</div>}
          {group && !find && <button onClick={() => setGroup(null)} className="py-1.5 font-medium text-indigo-700">Showing {group.name}. Show all stocks</button>}
        </div>
        <Table key={`${way}${view}${group?.name}${find}`} rows={rows} d={d} />
      </Card>
      <Card className="pt-4"><h2 className="px-5 text-base font-semibold text-gray-900">Markets, sectors and commodities in a wave</h2><Table rows={d.funds.filter((x) => x.stage && x.stage !== 'Ended')} d={d} /></Card>
    </div>
  )
}
