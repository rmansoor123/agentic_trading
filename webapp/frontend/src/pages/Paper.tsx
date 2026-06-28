import { useState } from 'react'
import { api } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { pct, signedPct, usd } from '../lib/format'
import { Card, PageHeader, Button, Stat, Spinner, ErrorBanner, Empty, Badge, DirectionBadge } from '../components/ui'

export default function Paper() {
  const dates = useAsync(() => api.dates(), [])
  const journal = useAsync(() => api.paperJournal(), [])
  const live = useAsync(() => api.paperLivescorecard(), [])
  const [recording, setRecording] = useState(false)
  const [recordError, setRecordError] = useState<string | null>(null)

  async function recordToday() {
    if (!dates.data?.length) return
    setRecording(true); setRecordError(null)
    try {
      await api.paperRecord(dates.data[dates.data.length - 1])
      journal.reload(); live.reload()
    } catch (e) {
      setRecordError((e as Error).message)
    } finally {
      setRecording(false)
    }
  }

  return (
    <div>
      <PageHeader title="Paper" subtitle="Logged recommendations and how they actually played out vs SPY">
        <Button onClick={recordToday} disabled={recording}>
          {recording ? 'Recording…' : 'Record latest day'}
        </Button>
      </PageHeader>

      {recordError && <div className="mb-4"><ErrorBanner message={recordError} /></div>}

      {live.loading ? <Spinner label="Evaluating outcomes…" /> : live.error ? (
        <ErrorBanner message={live.error} />
      ) : live.data && (
        <>
          <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
            <Stat label="Evaluated" value={live.data.num_evaluated} />
            <Stat label="Realized win rate" value={pct(live.data.win_rate)}
              sub={`backtest ${pct(live.data.expected_win_rate)}`}
              tone={live.data.divergence ? 'bad' : 'default'} />
            <Stat label="Avg excess vs SPY" value={signedPct(live.data.avg_excess_return)}
              tone={live.data.avg_excess_return >= 0 ? 'good' : 'bad'} />
            <Stat label="Avg forward return" value={signedPct(live.data.avg_forward_return)}
              tone={live.data.avg_forward_return >= 0 ? 'good' : 'bad'} />
          </div>
          <div className="mb-6">
            <Card className={`p-4 ${live.data.divergence ? 'border-l-4 border-red-500' : 'border-l-4 border-emerald-500'}`}>
              <span className="text-sm text-gray-700">{live.data.note}</span>
            </Card>
          </div>
        </>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <div className="border-b border-gray-100 px-4 py-3 text-sm font-semibold text-gray-700">
            Journal {journal.data && <span className="text-gray-400">({journal.data.length})</span>}
          </div>
          {journal.loading ? <Spinner /> : journal.error ? <ErrorBanner message={journal.error} /> :
            !journal.data?.length ? <Empty message="No recommendations recorded yet. Click “Record latest day”." /> : (
            <div className="max-h-96 overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-white text-left text-xs uppercase tracking-wide text-gray-400">
                  <tr>
                    <th className="px-4 py-2 font-medium">Date</th>
                    <th className="px-4 py-2 font-medium">Ticker</th>
                    <th className="px-4 py-2 font-medium">Dir</th>
                    <th className="px-4 py-2 text-right font-medium">Entry</th>
                  </tr>
                </thead>
                <tbody>
                  {journal.data.map((r, i) => (
                    <tr key={i} className="border-b border-gray-50">
                      <td className="tnum px-4 py-2 text-gray-500">{r.as_of}</td>
                      <td className="px-4 py-2 font-medium text-gray-900">{r.ticker}</td>
                      <td className="px-4 py-2"><DirectionBadge dir={r.direction} /></td>
                      <td className="tnum px-4 py-2 text-right text-gray-700">{usd(r.entry_ref_price, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="overflow-hidden">
          <div className="border-b border-gray-100 px-4 py-3 text-sm font-semibold text-gray-700">
            Outcomes (5-day forward vs SPY)
          </div>
          {live.loading ? <Spinner /> : !live.data?.outcomes.length ? (
            <Empty message="Outcomes appear once recorded days have 5+ days of forward data." />
          ) : (
            <div className="max-h-96 overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-white text-left text-xs uppercase tracking-wide text-gray-400">
                  <tr>
                    <th className="px-4 py-2 font-medium">Date</th>
                    <th className="px-4 py-2 font-medium">Ticker</th>
                    <th className="px-4 py-2 text-right font-medium">Return</th>
                    <th className="px-4 py-2 text-right font-medium">Excess</th>
                    <th className="px-4 py-2 text-center font-medium">Worked</th>
                  </tr>
                </thead>
                <tbody>
                  {live.data.outcomes.map((o, i) => (
                    <tr key={i} className="border-b border-gray-50">
                      <td className="tnum px-4 py-2 text-gray-500">{o.as_of}</td>
                      <td className="px-4 py-2 font-medium text-gray-900">{o.ticker}</td>
                      <td className={`tnum px-4 py-2 text-right ${o.forward_return >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                        {signedPct(o.forward_return)}
                      </td>
                      <td className={`tnum px-4 py-2 text-right ${o.excess_return >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                        {signedPct(o.excess_return)}
                      </td>
                      <td className="px-4 py-2 text-center">
                        <Badge tone={o.worked ? 'green' : 'red'}>{o.worked ? 'yes' : 'no'}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
