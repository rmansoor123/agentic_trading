import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from '../components/ui'
import { api, type StockSign, type ThemeLeader, type ThemeNow, type ThemesResponse, type ThemeTest, type ThemeYear } from '../lib/api'
import { tone } from '../lib/macro'
import { useAsync } from '../lib/useAsync'

const whole = (v: number | null | undefined) => (v == null ? '—' : `${v > 0 ? '+' : ''}${Math.round(v * 100).toLocaleString('en-US')}%`)
const one = (v: number | null | undefined) => (v == null ? '—' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`)
const share = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v * 100)}%`)
const shade = (v: number) => (v >= 0.5 ? 'bg-emerald-300 text-emerald-950' : v >= 0.2 ? 'bg-emerald-100 text-emerald-900' : v <= -0.4 ? 'bg-red-300 text-red-950' : v <= -0.15 ? 'bg-red-100 text-red-900' : 'text-gray-700')
const Ticker = ({ t }: { t: string }) => <Link to={`/research?ticker=${t}`} className="font-semibold text-indigo-700 hover:underline">{t}</Link>

function Money({ title, note, rows }: { title: string; note: string; rows: ThemeNow[] }) {
  return (
    <div className="min-w-0">
      <h4 className="text-sm font-semibold text-gray-900">{title}</h4>
      <p className="mt-0.5 text-xs text-gray-500">{note}</p>
      <table className="tnum mt-2 w-full text-[13px]">
        <thead><tr className="text-right text-xs text-gray-500"><th className="text-left font-medium">Theme</th><th className="px-2 font-medium">Trading vs usual</th><th className="px-2 font-medium">3 months</th><th className="px-2 font-medium">This year</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.theme} className="border-t border-gray-100 text-right align-top">
            <td className="py-1.5 text-left"><span className="font-medium text-gray-800">{r.theme}</span> <span className="text-xs text-gray-400">{r.fund}</span>
              <div className="flex flex-wrap gap-x-2 text-xs">{r.stocks.slice(0, 5).map((t) => <Ticker key={t} t={t} />)}</div></td>
            <td className="px-2 py-1.5 text-gray-700">{r.money?.toFixed(1)}x</td><td className={`px-2 py-1.5 ${tone(r.m3)}`}>{whole(r.m3)}</td><td className={`px-2 py-1.5 ${tone(r.ytd)}`}>{whole(r.ytd)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function Next({ r, k }: { r: ThemeLeader; k: '1' | '2' | '3' }) {
  const v = r.next[k]
  const spy = r.spy_next[k]
  if (v == null || spy == null) return <td className="px-2 text-gray-300">—</td>
  return <td className={`px-2 ${v > spy ? 'text-emerald-700' : 'text-red-700'}`} title={`S&P 500: ${whole(spy)}`}>{whole(v)}{r.unfinished.includes(Number(k)) && <span className="text-gray-400"> so far</span>}</td>
}

function Year({ y }: { y: ThemeYear }) {
  return (
    <tbody>
      <tr className="border-t-2 border-gray-200 bg-gray-50"><td colSpan={7} className="px-2 py-1.5">
        <span className="text-sm font-semibold text-gray-900">{y.year}</span> <span className="ml-2 text-xs text-gray-500">S&P 500 {whole(y.spy)}. Worst: {y.bottom.map((b) => `${b.theme} ${whole(b.ret)}`).join(', ')}</span>
      </td></tr>
      {y.top.map((r) => (
        <tr key={r.theme} className="border-t border-gray-100 text-right">
          <td className="px-2 py-1 text-left font-medium text-gray-800">{r.theme}{r.stand_in && <span className="text-gray-400" title="No fund existed: today's stocks in this industry stand in">*</span>}</td>
          <td className={`px-2 font-semibold ${tone(r.ret)}`}>{whole(r.ret)}</td><Next r={r} k="1" /><Next r={r} k="2" /><Next r={r} k="3" />
          <td className="px-2 text-gray-600">{whole(r.fall)}</td>
          <td className="whitespace-nowrap px-2 text-left text-xs text-gray-500">{r.stocks.map((s) => <span key={s.ticker} className="mr-3"><Ticker t={s.ticker} /> {whole(s.ret)}</span>)}</td>
        </tr>
      ))}
    </tbody>
  )
}

function Grid({ d }: { d: ThemesResponse }) {
  const years = d.years.map((y) => y.year)
  const groups = [...new Set(d.grid.map((g) => g.group))]
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="tnum text-right text-[11px]">
        <thead><tr className="text-gray-500"><th className="sticky left-0 bg-white pr-3 text-left font-medium">Theme</th>{years.map((y) => <th key={y} className="px-1 font-medium">{y}</th>)}</tr></thead>
        {groups.map((g) => (
          <tbody key={g}>
            <tr><td className="sticky left-0 bg-white pt-2 text-left text-xs font-semibold text-gray-700">{g}</td></tr>
            {d.grid.filter((r) => r.group === g).map((r) => (
              <tr key={r.theme}>
                <td className="sticky left-0 whitespace-nowrap bg-white pr-3 text-left text-gray-800" title={r.fund ? `${r.fund}, since ${r.opened || '2010'}` : 'No fund'}>{r.theme} <span className="text-gray-400">{r.fund}</span></td>
                {years.map((y) => {
                  const v = r.years[y]
                  return <td key={y} className={`border border-white px-1 py-0.5 ${v ? shade(v[0]) : 'text-gray-200'} ${v?.[1] ? 'italic' : ''}`}>{v ? Math.round(v[0] * 100).toLocaleString('en-US') : '·'}</td>
                })}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  )
}

function Tests({ rows }: { rows: ThemeTest[] }) {
  const names = [...new Set(rows.map((r) => r.reading))]
  const at = (k: string, end: string) => rows.find((r) => r.reading === k && r.end === end)
  const cell = (r?: ThemeTest) => <><td className={`px-2 ${tone(r?.vs_average)}`}>{one(r?.vs_average)}</td><td className="px-2 text-gray-600">{r ? r.t.toFixed(1) : '—'}</td></>
  return (
    <table className="tnum mt-3 w-full text-[13px]">
      <thead className="text-xs text-gray-500">
        <tr className="text-right"><th /><th colSpan={2} className="px-2 text-center font-medium">Highest fifth</th><th colSpan={2} className="px-2 text-center font-medium">Lowest fifth</th></tr>
        <tr className="text-right"><th className="text-left font-medium">What we looked at</th><th className="px-2 font-medium">Next year</th><th className="px-2 font-medium">Strength</th><th className="px-2 font-medium">Next year</th><th className="px-2 font-medium">Strength</th></tr>
      </thead>
      <tbody>{names.sort((a, b) => Math.abs(at(b, 'bottom')?.t ?? 0) - Math.abs(at(a, 'bottom')?.t ?? 0)).map((k) => (
        <tr key={k} className={`border-t border-gray-100 text-right ${at(k, 'bottom')?.passed || at(k, 'top')?.passed ? 'bg-emerald-50 font-medium' : ''}`}><td className="py-1 text-left text-gray-800">{at(k, 'top')?.name}</td>{cell(at(k, 'top'))}{cell(at(k, 'bottom'))}</tr>
      ))}</tbody>
    </table>
  )
}

function Signs({ rows }: { rows: StockSign[] }) {
  const good = rows.filter((r) => r.double != null).sort((a, b) => b.double! / b.base_double! - a.double! / a.base_double!)
  return (
    <div className="overflow-x-auto"><table className="tnum mt-3 w-full min-w-[640px] text-[13px]">
      <thead><tr className="text-right text-xs text-gray-500"><th className="text-left font-medium">Sign, seen on the day</th><th className="px-2 font-medium">Stocks at a time</th><th className="px-2 font-medium">Doubled in a year</th><th className="px-2 font-medium">Usual</th><th className="px-2 font-medium">Halved</th><th className="px-2 font-medium">Usual</th><th className="px-2 font-medium">Typical return</th><th className="px-2 font-medium">Usual</th></tr></thead>
      <tbody>{good.map((r) => (
        <tr key={r.sign} className={`border-t border-gray-100 text-right ${r.useful ? 'bg-emerald-50 font-medium' : ''}`}>
          <td className="py-1 text-left text-gray-800">{r.name}</td><td className="px-2 text-gray-600">{Math.round(r.a_time!)}</td><td className="px-2 text-gray-900">{one(r.double).replace('+', '')}</td><td className="px-2 text-gray-400">{one(r.base_double).replace('+', '')}</td>
          <td className="px-2 text-gray-900">{one(r.halve).replace('+', '')}</td><td className="px-2 text-gray-400">{one(r.base_halve).replace('+', '')}</td><td className={`px-2 ${tone(r.median)}`}>{one(r.median)}</td><td className="px-2 text-gray-400">{one(r.base_median)}</td>
        </tr>
      ))}</tbody>
    </table></div>
  )
}

export default function Themes() {
  const { data: d, loading, error } = useAsync(() => api.themes(), [])
  const [all, setAll] = useState(false)
  if (loading) return <Spinner label="Loading themes…" />
  if (error) return <ErrorBanner message={error} />
  const header = <PageHeader title="Themes" subtitle="Which themes led each year, what they did next, and where trading is picking up now." />
  if (!d?.available) return <div>{header}<Card className="p-4"><p className="text-sm text-gray-500">Not built yet. The next nightly run builds it.</p></Card></div>
  const [y1, , y3] = d.summary
  const into = d.now.filter((r) => r.signal === 'in').sort((a, b) => b.money! - a.money!)
  const out = d.now.filter((r) => r.signal === 'out').sort((a, b) => a.money! - b.money!)
  const top = d.tests?.find((t) => t.reading === 'money' && t.end === 'top')
  const low = d.tests?.find((t) => t.reading === 'money' && t.end === 'bottom')
  const opened = d.launches?.find((x) => x.months === 36)
  return (
    <div className="space-y-4">
      {header}
      <Card className="p-5">
        <h2 className="text-lg font-semibold text-gray-900">What the record says</h2>
        <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-gray-800">
          <li><b>Last year's winners are a coin toss.</b> A year's five best themes beat the S&P 500 the next year {share(y1.beat)} of the time, and over three years {share(y3.beat)}. {share(y1.lost)} lost money in the first year.</li>
          {top && low && <li><b>Trading volume is the one early sign that held up.</b> Themes whose funds traded far more than usual beat the average theme by {one(top.vs_average).replace('+', '')} over the next year. Those where trading dried up trailed it by {one(Math.abs(low.vs_average)).replace('+', '')}.</li>}
          {opened && <li><b>A new theme fund is a warning.</b> {share(opened.behind)} of theme funds were behind the S&P 500 three years after they opened, and the typical fund trailed by {Math.round(Math.abs(opened.median) * 100)} points.</li>}
        </ul>
        <p className="mt-3 text-xs text-gray-400">Closing prices of {d.as_of}, dividends included.</p>
      </Card>

      <Card className="p-5">
        <h3 className="text-base font-semibold text-gray-900">Where trading is picking up or drying up</h3>
        <p className="mt-1 text-xs text-gray-500">Dollars traded in each theme's fund over the past 3 months, against the year before. It ranks themes against each other over about a year. It has not reliably beaten the S&P 500, it is weaker among the largest funds, and even the drying-up group usually rose, so a short here needs its own reason.</p>
        <div className="mt-3 grid gap-6 lg:grid-cols-2"><Money title="Picking up: look here for buys" note="The fifth of themes with the biggest rise in trading." rows={into} /><Money title="Drying up: look here for shorts" note="The fifth with the biggest drop. Avoid buying these." rows={out} /></div>
      </Card>

      <Card className="p-5">
        <h3 className="text-base font-semibold text-gray-900">The five best themes of each year, and what came next</h3>
        <p className="mt-1 text-xs text-gray-500">The next columns are the total return from the end of that year. Green beat the S&P 500, red did not. "Deepest fall" is the largest drop from a high in those three years. An asterisk means no fund existed yet, so today's stocks in that industry stand in, which makes the early years look better than they were.</p>
        <div className="mt-3 overflow-x-auto"><table className="tnum w-full min-w-[820px] text-[13px]">
          <thead><tr className="text-right text-xs text-gray-500"><th className="px-2 text-left font-medium">Theme</th><th className="px-2 font-medium">That year</th><th className="px-2 font-medium">1 year on</th><th className="px-2 font-medium">2 years on</th><th className="px-2 font-medium">3 years on</th><th className="px-2 font-medium">Deepest fall</th><th className="px-2 text-left font-medium">Known names that led</th></tr></thead>
          {(all ? d.years : d.years.slice(0, 10)).map((y) => <Year key={y.year} y={y} />)}
        </table></div>
        <button type="button" onClick={() => setAll(!all)} className="mt-3 text-sm font-medium text-indigo-700 hover:underline">{all ? 'Show the last 10 years' : `Show all years back to ${d.years[d.years.length - 1].year}`}</button>
      </Card>

      <Card className="p-5">
        <h3 className="text-base font-semibold text-gray-900">Every theme, every year</h3>
        <p className="mt-1 text-xs text-gray-500">Return in percent. Dark green is a gain of 50% or more, dark red a loss of 40% or more. Italic means stocks stand in for a fund that did not exist yet.</p>
        <Grid d={d} />
      </Card>

      {d.stocks && (
        <Card className="p-5">
          <h3 className="text-base font-semibold text-gray-900">Early signs in stocks that doubled</h3>
          <p className="mt-1 text-xs text-gray-500">{d.stocks.stocks.toLocaleString('en-US')} US stocks, checked every June and December from {d.stocks.from.slice(0, 4)} to {d.stocks.to.slice(0, 4)}, using only what was public that day. "Usual" is every stock that could be judged. The bar we set beforehand: at least 1.5 times the usual chance of doubling in both halves, and a better average return in two thirds of the checks. Green rows met it.</p>
          <p className="mt-2 text-sm text-gray-800"><b>These signs find stocks that move a lot, not stocks that go up.</b> Losing money, a deep fall, a price that already doubled and a surge in trading each raise the chance of doubling about three times. They raise the chance of halving about as much.{d.stocks.signs.some((s) => s.useful && s.wins! < 0.7) && ' The green row only just met the bar, so treat it as a hint.'} Fast sales growth, alone or with a strong price, did not lead to better returns.</p>
          <Signs rows={d.stocks.signs} />
        </Card>
      )}

      {d.tests && (
        <Card className="p-5">
          <div className="flex flex-wrap items-center gap-2"><h3 className="text-base font-semibold text-gray-900">Early signs in themes</h3><Badge>{d.tests.filter((t) => t.passed).length} of {d.tests.length} one-year tests pass</Badge></div>
          <p className="mt-1 text-xs text-gray-500">Each month since 2007, themes ranked by one measure, then followed for a year against the average theme. Real funds only. Strength of 3 or more (or -3 or less) is our bar. The green row is the one with a pass.</p>
          <Tests rows={d.tests} />
        </Card>
      )}
    </div>
  )
}
