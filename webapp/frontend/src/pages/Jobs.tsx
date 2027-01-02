import { api, type JobRow } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { FreshTable } from '../components/Register'
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from '../components/ui'

const STATE: Record<JobRow['state'], { label: string; tone: 'green' | 'red' | 'amber' | 'gray' }> = {
  ok: { label: 'OK', tone: 'green' },
  problem: { label: 'Problem', tone: 'red' },
  waiting: { label: 'Waiting', tone: 'amber' },
  unknown: { label: 'No record', tone: 'gray' },
}

export default function Jobs() {
  const { data, loading, error } = useAsync(() => api.jobs(), [])
  return (
    <>
      <PageHeader title="Jobs" subtitle="Whether each scheduled job did its latest run. Times are Pacific." />
      {loading && <Spinner />}
      {error && <ErrorBanner message={error} />}
      {data && (
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-gray-100 text-xs text-gray-500">
              <tr>{['Job', 'Status', 'Detail', 'Last run for', 'Schedule'].map((h) => <th key={h} className="px-4 py-3 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {data.jobs.map((j) => (
                <tr key={j.job}>
                  <td className="whitespace-nowrap px-4 py-3 font-medium text-gray-900">{j.job}</td>
                  <td className="whitespace-nowrap px-4 py-3"><Badge tone={STATE[j.state].tone}>{STATE[j.state].label}</Badge></td>
                  <td className="px-4 py-3 text-gray-700">{j.detail}</td>
                  <td className="tnum whitespace-nowrap px-4 py-3 text-gray-500">{j.last ?? '—'}</td>
                  <td className="px-4 py-3 text-gray-500">{j.schedule}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <div className="mt-6 text-sm text-gray-700"><FreshTable /></div>
    </>
  )
}
