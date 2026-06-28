import { api } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { Card, PageHeader, Spinner, ErrorBanner, Badge } from '../components/ui'

export default function Strategies() {
  const strategies = useAsync(() => api.strategies(), [])

  return (
    <div>
      <PageHeader title="Strategies" subtitle="Registered baseline strategies and their tunable parameters" />

      {strategies.loading && <Spinner />}
      {strategies.error && <ErrorBanner message={strategies.error} />}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        {strategies.data?.map((s) => (
          <Card key={s.name} className="p-6">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-gray-900">{s.label}</h3>
              <Badge tone="indigo">{s.name}</Badge>
            </div>
            <p className="mt-2 text-sm leading-relaxed text-gray-500">{s.description}</p>
            <div className="mt-4 border-t border-gray-100 pt-4">
              <div className="mb-2 text-xs font-medium uppercase tracking-wide text-gray-400">
                Default parameters
              </div>
              <div className="flex flex-wrap gap-2">
                {Object.entries(s.params).map(([k, v]) => (
                  <span key={k} className="tnum inline-flex items-center gap-1 rounded-md bg-gray-50 px-2 py-1 text-xs text-gray-600">
                    <span className="text-gray-400">{k.replace(/_/g, ' ')}</span>
                    <span className="font-semibold text-gray-800">{v}</span>
                  </span>
                ))}
              </div>
            </div>
          </Card>
        ))}
      </div>

      <p className="mt-6 text-xs text-gray-400">
        Strategies plug into the engine via a registry — adding one never edits the runner (REQ-2.2).
        The “Today” page combines all three into a weighted ensemble.
      </p>
    </div>
  )
}
