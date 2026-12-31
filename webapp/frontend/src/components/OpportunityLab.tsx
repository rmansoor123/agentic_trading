import { useState } from 'react'
import { api, type LabMeasure, type LabResult, type LabSpec, type ScoreName, type SetupKind, type WaveCategory } from '../lib/api'
import { pct, signedPct } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { HOLDS, KINDS, points, range, signed } from './Opportunities'
import { Button, Card, Empty, ErrorBanner, Spinner } from './ui'

const EXITS: Record<LabSpec['exit'], string> = { time: 'After the holding time', stop: 'Stop, or after the holding time', two: 'Stop, or twice the risk', three: 'Stop, or three times the risk' }
const SCORES: Record<ScoreName, string> = { potential: 'Movement potential', direction: 'Direction', readiness: 'Entry readiness', alignment: 'Market alignment', risk: 'Low risk' }
const field = 'mt-1 block w-full rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-900', label = 'text-sm font-medium text-gray-700'
const words = (s: LabSpec) => `${s.kinds.map((k) => KINDS[k]).join(', ')}; ${HOLDS[s.category]}; ${s.side === 'both' ? 'buys and shorts' : s.side === 'buy' ? 'buys' : 'shorts'}; ${EXITS[s.exit].toLowerCase()}`

function Result({ m, title, runs }: { m: LabMeasure; title: string; runs: number }) {
  if (m.trades < 50) return <Card className="p-5 text-sm text-gray-700"><h3 className="text-base font-semibold text-gray-900">{title}</h3><p className="mt-1">Only {m.trades} trades match. At least 50 are needed to say anything.</p></Card>
  const good = m.ex && m.ex.low > 0 && (m.luck ?? 1) < 0.05
  const rows: [string, string][] = [['Trades', m.trades.toLocaleString()], ['Average after costs', signedPct(m.net!, 2)], ['Made money', pct(m.win!, 0)], ['When right, when wrong', `${signedPct(m.gain!, 1)}, ${signedPct(m.loss!, 1)}`],
    ['Against the average stock, points', m.ex ? `${points(m.ex)} (${range(m.ex)})` : 'too few months'], [`Chance of luck, corrected for ${runs} ${runs === 1 ? 'mix' : 'mixes'} tried`, m.luck == null ? '—' : pct(m.luck, 0)],
    ['Best fifth by score against the rest, points', m.sorting ? `${points(m.sorting)} (${range(m.sorting)})` : '—'], ['Deepest fall of the running monthly total', signedPct(m.fall!, 0)]]
  return (
    <Card className="p-5 text-sm text-gray-700">
      <h3 className="text-base font-semibold text-gray-900">{title}</h3>
      <p className="mt-1">{good ? 'Ahead of the average stock by more than luck explains.' : m.ex && m.ex.high < 0 ? 'Behind the average stock.' : 'No dependable lead over the average stock.'}</p>
      <dl className="mt-2">{rows.map(([a, b]) => <div key={a} className="flex justify-between gap-4 border-t border-gray-100 py-1.5"><dt>{a}</dt><dd className="tnum text-right text-gray-900">{b}</dd></div>)}</dl>
      <h4 className="mt-3 font-medium text-gray-900">Lead by year, points a trade</h4>
      <ul className="tnum mt-1 flex flex-wrap gap-x-4 gap-y-1">{m.years!.map((y) => <li key={y.y}>{y.y} <span className={y.ex >= 0 ? 'text-emerald-700' : 'text-red-700'}>{signed(y.ex)}</span></li>)}</ul>
    </Card>
  )
}

export function OpportunityLab() {
  const o = useAsync(() => api.labOptions(), []), [edit, setEdit] = useState<LabSpec | null>(null), [res, setRes] = useState<LabResult | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null)
  if (o.loading && !o.data) return <Spinner />
  if (o.error) return <ErrorBanner message={o.error} />
  if (!o.data?.available) return <Empty message="The past trades for the lab are not built yet." />
  const s = edit ?? o.data.default, set = (x: Partial<LabSpec>) => { setEdit({ ...s, ...x }); setRes(null) }
  const go = (check: boolean) => { setBusy(true); setErr(null); api.labRun(s, check).then((r) => { setRes(r); o.reload() }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false)) }
  const flip = <T,>(list: T[], x: T) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x])
  const num = (k: 'least' | 'most_risk' | 'agree' | 'top', text: string, lo: number, hi: number) => <label className={label}>{text}<input type="number" min={lo} max={hi} value={s[k]} onChange={(e) => set({ [k]: Number(e.target.value) })} className={field} /></label>
  return (
    <div className="space-y-4">
      <Card className="p-5">
        <h2 className="text-lg font-semibold text-gray-900">Try a mix on past trades</h2>
        <p className="mt-1 max-w-3xl text-sm text-gray-700">You see 2014 to 2020 first. The later years stay closed until you ask for them, because a mix chosen by looking at them proves nothing. Every mix is counted: the more you try, the better one of them looks by luck alone.</p>
        <fieldset className="mt-4"><legend className={label}>Setups</legend><div className="mt-1 flex flex-wrap gap-x-5 gap-y-2">{(Object.keys(o.data.kinds) as SetupKind[]).map((k) => <label key={k} className="flex items-center gap-2 text-sm text-gray-800"><input type="checkbox" checked={s.kinds.includes(k)} onChange={() => set({ kinds: flip(s.kinds, k) })} />{o.data!.kinds[k]}</label>)}</div></fieldset>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className={label}>Holding time<select value={s.category} onChange={(e) => set({ category: e.target.value as WaveCategory })} className={field}>{(Object.keys(HOLDS) as WaveCategory[]).map((k) => <option key={k} value={k}>{HOLDS[k]}</option>)}</select></label>
          <label className={label}>Side<select value={s.side} onChange={(e) => set({ side: e.target.value as LabSpec['side'] })} className={field}><option value="both">Buys and shorts</option><option value="buy">Buys</option><option value="short">Shorts</option></select></label>
          <label className={label}>Exit<select value={s.exit} onChange={(e) => set({ exit: e.target.value as LabSpec['exit'] })} className={field}>{(Object.keys(EXITS) as LabSpec['exit'][]).map((k) => <option key={k} value={k}>{EXITS[k]}</option>)}</select></label>
          {num('top', 'Best of each day and side (0: all)', 0, 50)}
          {num('least', 'Lowest score', 0, 95)}
          {num('most_risk', 'Highest risk', 5, 100)}
          {num('agree', 'Strategies that agree, at least', 0, 5)}
          <label className="flex items-end gap-2 pb-2 text-sm text-gray-800"><input type="checkbox" checked={s.clean} onChange={() => set({ clean: !s.clean })} />No strategy on the other side</label>
        </div>
        <fieldset className="mt-4"><legend className={label}>Weight of each score, 0 to 5</legend><div className="mt-1 grid gap-4 sm:grid-cols-3 lg:grid-cols-5">{(Object.keys(SCORES) as ScoreName[]).map((k) => <label key={k} className="text-sm text-gray-700">{SCORES[k]}<input type="number" min={0} max={5} step={0.5} value={s.weights[k]} onChange={(e) => set({ weights: { ...s.weights, [k]: Number(e.target.value) } })} className={field} /></label>)}</div></fieldset>
        <fieldset className="mt-4"><legend className={label}>Only in these markets (none chosen: all)</legend><div className="mt-1 flex flex-wrap gap-x-5 gap-y-2">{o.data.markets.map((m) => <label key={m} className="flex items-center gap-2 text-sm text-gray-800"><input type="checkbox" checked={s.markets.includes(m)} onChange={() => set({ markets: flip(s.markets, m) })} />{m[0].toUpperCase() + m.slice(1)}</label>)}</div></fieldset>
        <div className="mt-5 flex flex-wrap items-center gap-3"><Button onClick={() => go(false)} disabled={busy || !s.kinds.length}>{busy ? 'Running' : 'Run on 2014 to 2020'}</Button>{res && !res.check && <Button variant="secondary" onClick={() => go(true)} disabled={busy}>Open 2021 to 2026</Button>}</div>
        {err && <div className="mt-3"><ErrorBanner message={err} /></div>}
      </Card>
      {res && <div className="grid gap-4 xl:grid-cols-2"><Result m={res.learn} title="2014 to 2020" runs={res.runs} />{res.check && <Result m={res.check} title="2021 to 2026" runs={res.runs} />}</div>}
      {o.data.runs.length > 0 && <Card className="p-5 text-sm text-gray-700"><h3 className="text-base font-semibold text-gray-900">Mixes tried</h3><div className="mt-2 overflow-x-auto"><table className="w-full"><thead><tr className="text-xs text-gray-600"><th className="pb-2 text-left font-medium">Mix</th><th className="px-2 pb-2 text-right font-medium">Trades</th><th className="px-2 pb-2 text-right font-medium">Lead, 2014 to 2020</th><th className="px-2 pb-2 text-right font-medium">Lead, 2021 to 2026</th><th /></tr></thead>
        <tbody>{o.data.runs.map((r) => { const f = (x: number | null | undefined) => (x == null ? '—' : signed(x)); return <tr key={r.at + String(r.checked)} className="border-t border-gray-100"><td className="py-1.5 pr-2">{words(r.spec)}</td><td className="tnum px-2 py-1.5 text-right">{r.learn.trades.toLocaleString()}</td><td className="tnum px-2 py-1.5 text-right">{f(r.learn.ex)}</td><td className="tnum px-2 py-1.5 text-right">{r.checked ? f(r.check?.ex) : 'closed'}</td><td className="px-2 py-1.5 text-right"><button onClick={() => { setEdit(r.spec); setRes(null) }} className="font-medium text-indigo-700 hover:text-indigo-900">Use</button></td></tr> })}</tbody></table></div></Card>}
    </div>
  )
}
