import type { LeadFilters } from '../lib/api'

const MCAP_PRESETS: { label: string; min?: number; max?: number }[] = [
  { label: 'All' },
  { label: 'Mega', min: 200e9 },
  { label: 'Large', min: 10e9, max: 200e9 },
  { label: 'Mid', min: 2e9, max: 10e9 },
  { label: 'Small', min: 300e6, max: 2e9 },
  { label: 'Micro', max: 300e6 },
]

const inputCls =
  'w-24 rounded-md border border-gray-300 bg-white px-2 py-1 text-sm tnum focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100'

export default function FilterBar({ filters, sectors, matchCount, totalMatches, onChange, onReset }: {
  filters: LeadFilters
  sectors: string[]
  matchCount: number
  totalMatches?: number
  onChange: (f: LeadFilters) => void
  onReset: () => void
}) {
  const set = (patch: Partial<LeadFilters>) => onChange({ ...filters, ...patch })
  const toB = (v: number | undefined) => (v == null ? '' : String(v / 1e9))
  const fromB = (s: string): number | undefined => (s.trim() === '' ? undefined : Number(s) * 1e9)

  const activePreset = (p: typeof MCAP_PRESETS[number]) =>
    (p.min ?? undefined) === filters.mcap_min && (p.max ?? undefined) === filters.mcap_max

  return (
    <div className="mb-5 space-y-3 rounded-xl bg-white p-4 shadow-[0_1px_3px_rgba(0,0,0,0.08)]">
      {/* market cap */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="w-20 text-xs font-semibold uppercase tracking-wide text-gray-400">Mkt Cap</span>
        {MCAP_PRESETS.map((p) => (
          <button
            key={p.label}
            onClick={() => set({ mcap_min: p.min, mcap_max: p.max })}
            className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
              activePreset(p) ? 'bg-indigo-600 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
            }`}
          >
            {p.label}
          </button>
        ))}
        <span className="ml-2 text-xs text-gray-400">from $</span>
        <input className={inputCls} type="number" placeholder="B" value={toB(filters.mcap_min)}
          onChange={(e) => set({ mcap_min: fromB(e.target.value) })} />
        <span className="text-xs text-gray-400">to $</span>
        <input className={inputCls} type="number" placeholder="B" value={toB(filters.mcap_max)}
          onChange={(e) => set({ mcap_max: fromB(e.target.value) })} />
        <span className="text-xs text-gray-400">B</span>
      </div>

      {/* row 2: sector, direction, score, liquidity */}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <label className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-400">
          Sector
          <select
            className="rounded-md border border-gray-300 bg-white px-2 py-1 text-sm font-normal normal-case text-gray-700"
            value={filters.sectors?.[0] ?? ''}
            onChange={(e) => set({ sectors: e.target.value ? [e.target.value] : undefined })}
          >
            <option value="">All sectors</option>
            {sectors.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>

        <div className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-gray-400">
          Direction
          {(['all', 'buy', 'sell'] as const).map((d) => (
            <button key={d} onClick={() => set({ direction: d })}
              className={`rounded-md px-2 py-1 text-xs font-medium normal-case transition-colors ${
                (filters.direction ?? 'all') === d ? 'bg-gray-800 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              }`}>
              {d === 'all' ? 'All' : d === 'buy' ? 'Buys' : 'Sells'}
            </button>
          ))}
        </div>

        <label className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-400">
          Score ≥ <span className="tnum w-6 text-gray-700">{filters.min_score ?? 0}</span>
          <input type="range" min={0} max={100} value={filters.min_score ?? 0}
            onChange={(e) => set({ min_score: Number(e.target.value) })} className="accent-indigo-600" />
        </label>

        <label className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-400">
          Price ≥ $
          <input className={inputCls + ' w-16'} type="number" value={filters.min_price ?? ''}
            onChange={(e) => set({ min_price: e.target.value ? Number(e.target.value) : undefined })} />
        </label>

        <label className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-400">
          $Vol ≥
          <input className={inputCls} type="number" placeholder="e.g. 1000000" value={filters.min_dollar_volume ?? ''}
            onChange={(e) => set({ min_dollar_volume: e.target.value ? Number(e.target.value) : undefined })} />
        </label>

        <div className="ml-auto flex items-center gap-3">
          <span className="tnum text-sm font-semibold text-gray-700">
            {matchCount.toLocaleString()} leads
            {totalMatches != null && totalMatches > matchCount && (
              <span className="font-normal text-gray-400"> · top of {totalMatches.toLocaleString()} matches</span>
            )}
          </span>
          <button onClick={onReset} className="text-xs font-medium text-indigo-600 hover:text-indigo-800">Reset</button>
        </div>
      </div>
    </div>
  )
}
