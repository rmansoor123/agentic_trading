import { api, type RunningStock, type TodayMoves } from '../lib/api'
import { todayName, useToday } from '../lib/useToday'
import { useAsync } from '../lib/useAsync'
import { usd, signedPct, mktcap } from '../lib/format'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'
import { News, Spark } from '../components/StockBits'
import { TodayNote, Why } from '../components/TodayBits'

function Row({ s, today }: { s: RunningStock; today: TodayMoves | null }) {
  const now = today?.values[s.ticker]?.move
  return (
    <tr className="border-t border-gray-100 align-top">
      <td className="w-56 py-3 pl-5 pr-2">
        <div className="font-semibold text-gray-900">{s.ticker}</div>
        <div className="max-w-[210px] truncate text-xs text-gray-500" title={s.name}>{s.name}</div>
        <div className="text-xs text-gray-400">{mktcap(s.market_cap)}</div>
      </td>
      <td className="w-28 px-2 py-3"><Spark values={s.chart} tone="#059669" /></td>
      {today?.on && <td className={`tnum w-20 px-2 py-3 text-right text-sm font-semibold ${(now ?? 0) >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>{now == null ? '—' : signedPct(now, 1)}</td>}
      <td className="tnum w-24 px-2 py-3 text-right text-sm font-medium text-gray-900">{signedPct(s.gain, 0)}</td>
      <td className="tnum w-24 px-2 py-3 text-right text-sm text-gray-600">{s.from_high > -0.005 ? 'at high' : signedPct(s.from_high, 0)}</td>
      <td className="tnum w-24 px-2 py-3 text-right text-sm text-gray-600">{s.days}</td>
      <td className="tnum w-24 px-2 py-3 text-right text-sm text-gray-600">{usd(s.last, 2)}</td>
      <td className="py-3 pl-4 pr-5">
        <Why label="Why it's here">rose {(s.gain * 100).toFixed(0)}% in 21 sessions (needs 30%) and is {s.from_high > -0.005 ? 'at its yearly high' : `${Math.abs(s.from_high * 100).toFixed(0)}% below its yearly high (5% at most)`}</Why>
        {s.headline ? <News h={s.headline} /> : <div className="mt-1 text-xs text-gray-400">No company story in 10 days</div>}
        {s.short_list && <div className="mt-1"><Badge tone="red">also on a tested short list</Badge></div>}
      </td>
    </tr>
  )
}

export default function Running() {
  const { data, loading, error } = useAsync(() => api.running(), [])
  const today = useToday('running')
  const pct = (x: number) => `${Math.round(x * 100)}%`
  return (
    <div>
      <PageHeader title="Running now" subtitle={data?.available
        ? `${data.count} stocks up 30%+ in 21 sessions and within 5% of their yearly high, after the ${data.as_of} close`
        : 'Stocks already moving up fast'}>
        <Badge tone="amber">Not a buy signal</Badge>
      </PageHeader>
      {loading && <Spinner />}
      {error && <ErrorBanner message={String(error)} />}
      {data && !data.available && <Empty message="The watchlist is built after the next evening run." />}
      {data?.available && (
        <>
          <div role="note" className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            <span className="font-semibold">For watching, not for buying on its own. </span>
            Over 13 years, {pct(data.odds.run)} of these rose another 20% within a month (similar stocks: {pct(data.odds.run_peers)}), but{' '}
            {pct(data.odds.crash)} fell 20%, and they lagged similar stocks in falling markets. Stocks in one theme tend to move together: count them as one idea.
          </div>
          <div className="mb-4"><TodayNote t={today} /></div>
          {data.themes.length === 0 && <Empty message="Nothing qualifies today." />}
          {data.themes.map((g) => (
            <Card key={g.theme} className="mb-5 overflow-x-auto">
              <div className="flex items-baseline gap-2 px-5 pb-1 pt-4">
                <h2 className="text-sm font-semibold text-gray-900">{g.theme}</h2>
                <span className="text-xs text-gray-500">{g.stocks.length} {g.stocks.length === 1 ? 'stock' : 'stocks'}</span>
              </div>
              <table className="w-full">
                <thead>
                  <tr className="text-xs text-gray-500">
                    <th className="py-2 pl-5 pr-2 text-left font-medium">Stock</th><th className="px-2 text-left font-medium">30 sessions</th>
                    {today?.on && <th className="px-2 text-right font-semibold text-gray-900">{todayName(today)}</th>}<th className="px-2 text-right font-medium">21 sessions</th><th className="px-2 text-right font-medium">From high</th>
                    <th className="px-2 text-right font-medium">Days here</th><th className="px-2 text-right font-medium">Last close</th>
                    <th className="pl-4 pr-5 text-left font-medium">Why it is here, and its latest story</th>
                  </tr>
                </thead>
                <tbody>{g.stocks.map((s) => <Row key={s.ticker} s={s} today={today} />)}</tbody>
              </table>
            </Card>
          ))}
        </>
      )}
    </div>
  )
}
