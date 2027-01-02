import { useState } from 'react'
import { api, type StrategyStatus } from '../lib/api'
import { useAsync } from '../lib/useAsync'
import { StrategyEvidenceTab } from '../components/Register'
import { Card, PageHeader, Badge, Spinner, ErrorBanner, Empty } from '../components/ui'

const TONE: Record<StrategyStatus, 'green' | 'amber' | 'red' | 'indigo' | 'gray'> = {
  passed: 'green', mixed: 'amber', failed: 'red', can_test: 'indigo', needs_data: 'gray', out_of_reach: 'gray',
}
const ORDER: StrategyStatus[] = ['passed', 'mixed', 'failed', 'can_test', 'needs_data', 'out_of_reach']

const TABS = [['known', 'Known strategies'], ['evidence', 'Evidence']] as const

export default function Library() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>('known')
  const { data, loading, error } = useAsync(() => api.library(), [])
  const [pick, setPick] = useState<StrategyStatus | null>(null)
  const [text, setText] = useState('')
  const all = data?.groups.flatMap((g) => g.strategies) ?? []
  const q = text.trim().toLowerCase()
  const groups = (data?.groups ?? []).map((g) => ({
    ...g,
    strategies: g.strategies.filter((s) => (!pick || s.status === pick)
      && (!q || `${g.group} ${s.name} ${s.how} ${s.who} ${s.source}`.toLowerCase().includes(q))),
  })).filter((g) => g.strategies.length > 0)
  const chip = (on: boolean) => `rounded-lg border px-3 py-1.5 text-sm font-medium ${on
    ? 'border-indigo-600 bg-indigo-50 text-indigo-700' : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`
  return (
    <div>
      <PageHeader title="Strategy library"
        subtitle={data ? `${data.count} known trading strategies, who uses them, and what our own tests found` : 'Known trading strategies and our own results'} />
      <div className="mb-5 flex flex-wrap gap-2">{TABS.map(([k, l]) => <button key={k} type="button" aria-pressed={k === tab} className={chip(k === tab)} onClick={() => setTab(k)}>{l}</button>)}</div>
      {tab === 'evidence' && <StrategyEvidenceTab />}
      {tab === 'known' && loading && <Spinner />}
      {tab === 'known' && error && <ErrorBanner message={String(error)} />}
      {tab === 'known' && data && (
        <>
          <div className="mb-5 flex flex-wrap items-center gap-2">
            <button type="button" aria-pressed={!pick} className={chip(!pick)} onClick={() => setPick(null)}>All {data.count}</button>
            {ORDER.map((k) => (
              <button key={k} type="button" aria-pressed={pick === k} className={chip(pick === k)} onClick={() => setPick(pick === k ? null : k)}>
                {data.status[k]} {all.filter((s) => s.status === k).length}
              </button>
            ))}
            <input type="search" value={text} onChange={(e) => setText(e.target.value)} aria-label="Search strategies"
              placeholder="Search a strategy or trader" className="ml-auto w-64 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm" />
          </div>
          {groups.length === 0 && <Empty message="No strategy matches." />}
          {groups.map((g) => (
            <Card key={g.group} className="mb-5 overflow-x-auto">
              <h2 className="px-5 pb-1 pt-4 text-sm font-semibold text-gray-900">{g.group}</h2>
              <table className="w-full min-w-[900px]">
                <thead>
                  <tr className="text-left text-xs text-gray-500">
                    <th className="w-[36%] py-2 pl-5 pr-3 font-medium">Strategy</th><th className="w-[22%] px-3 font-medium">Known users and source</th>
                    <th className="w-[10%] px-3 font-medium">Typical hold</th><th className="px-3 pr-5 font-medium">Our result, or what is missing</th>
                  </tr>
                </thead>
                <tbody>
                  {g.strategies.map((s) => (
                    <tr key={s.name} className="border-t border-gray-100 align-top text-sm">
                      <td className="py-3 pl-5 pr-3"><div className="font-semibold text-gray-900">{s.name}</div><div className="text-gray-600">{s.how}</div></td>
                      <td className="px-3 py-3"><div className="text-gray-700">{s.who}</div><div className="text-xs text-gray-500">{s.source}</div></td>
                      <td className="px-3 py-3 text-gray-600">{s.hold}</td>
                      <td className="px-3 py-3 pr-5"><Badge tone={TONE[s.status]}>{data.status[s.status]}</Badge><div className="mt-1 text-gray-600">{s.ours}</div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          ))}
        </>
      )}
    </div>
  )
}
