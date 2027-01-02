import { api } from '../lib/api'
import { useState } from 'react'
import { OpportunityLab } from '../components/OpportunityLab'
import { BookAccount, ConditionsLab, WavesLab } from '../components/Research'
import { EnginesLabPage } from '../components/EnginesLab'
import { TradesLab } from '../components/TradesLab'
import { RegimesLab } from '../components/RegimesLab'
import { PortfolioLab } from '../components/PortfolioLab'
import { FactorsLab, EarlyWavesLab } from '../components/Predictions'
import { Studies } from '../components/Register'
import { useAsync } from '../lib/useAsync'
import { Card, PageHeader, Spinner, ErrorBanner, Badge } from '../components/ui'

function CriteriaPanel() {
  const criteria = useAsync(() => api.criteria(), [])
  const c = criteria.data as Record<string, any> | null
  if (!c) return null
  const rows: [string, string][] = [
    ['Momentum', `12-1: ${c.momentum?.lookback}-day return, skip ${c.momentum?.skip}; top/bottom ${Math.round((c.momentum?.top_pct ?? 0) * 100)}%`],
    ['Trend (MA)', `${c.ma?.fast}/${c.ma?.slow} crossover`],
    ['Mean-reversion', `z-score vs ${c.mean_reversion?.lookback}-day mean, ±${c.mean_reversion?.entry_z}σ`],
    ['Stop', `${Math.round((c.stop_pct ?? 0) * 100)}% below entry`],
    ['Target', `${c.target_r}R (reward:risk)`],
    ['Risk / trade', `${((c.risk_per_trade ?? 0) * 100).toFixed(1)}% of account`],
    ['Tradeability', `price ≥ $${c.filters?.min_price}, $vol ≥ ${(c.filters?.min_dollar_volume ?? 0).toLocaleString()}`],
  ]
  return (
    <Card className="mb-6 p-6">
      <div className="mb-3 flex items-center gap-2">
        <h3 className="text-base font-semibold text-gray-900">Current criteria</h3>
        <Badge tone="gray">read-only · config.yaml</Badge>
      </div>
      <div className="grid grid-cols-1 gap-x-8 gap-y-2 sm:grid-cols-2">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between border-b border-gray-50 py-1 text-sm">
            <span className="text-gray-500">{k}</span>
            <span className="tnum text-right font-medium text-gray-800">{v}</span>
          </div>
        ))}
      </div>
    </Card>
  )
}

export default function Strategies() {
  const strategies = useAsync(() => api.strategies(), [])
  const [view, setView] = useState<'lab' | 'portfolio' | 'regimes' | 'trades' | 'engines' | 'factors' | 'early' | 'waves' | 'conditions' | 'book' | 'baseline'>('lab')

  return (
    <div>
      <PageHeader title="Strategies and lab" subtitle="Try mixes on past trades, and see what the research found about waves, conditions and the Daily Book as an account" />
      <div className="mb-4 flex flex-wrap gap-1 border-b border-gray-200">
        {([['lab', 'Try a mix'], ['portfolio', 'Portfolio and hedges'], ['regimes', 'Regimes and strategy fit'], ['trades', 'Trade management'], ['engines', 'Engines and board'], ['factors', 'Factors and models'], ['early', 'Early waves'], ['waves', 'Waves'], ['conditions', 'Conditions'], ['book', 'Daily Book account'], ['baseline', 'Baseline strategies']] as const).map(([v, label]) => (
          <button key={v} onClick={() => setView(v)} aria-pressed={v === view} className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium transition ${v === view ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-gray-500 hover:text-gray-800'}`}>{label}</button>
        ))}
      </div>
      {view === 'lab' ? <OpportunityLab /> : view === 'portfolio' ? <PortfolioLab /> : view === 'regimes' ? <RegimesLab /> : view === 'trades' ? <TradesLab /> : view === 'engines' ? <EnginesLabPage /> : view === 'factors' ? <FactorsLab /> : view === 'early' ? <><EarlyWavesLab /><Studies /></> : view === 'waves' ? <WavesLab /> : view === 'conditions' ? <ConditionsLab /> : view === 'book' ? <BookAccount /> : <>
      <CriteriaPanel />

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
      </>}
    </div>
  )
}
