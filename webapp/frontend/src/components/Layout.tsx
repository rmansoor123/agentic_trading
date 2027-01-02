import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAsync } from '../lib/useAsync'
import { api } from '../lib/api'
import { SessionNote } from './Register'

interface Item { to: string; label: string; icon: string; end?: boolean }
// the user's own order of work: the world, the industries, the stocks in play, the trades
const NAV: { title: string; items: Item[]; note?: string }[] = [
  { title: 'Start here', items: [
    { to: '/plan', label: 'Morning plan', icon: '➤' },
    { to: '/system', label: 'Trading system', icon: '◈' },
    { to: '/journal', label: 'Research and journal', icon: '✎' },
  ] },
  { title: '1. Global macro', items: [
    { to: '/market', label: 'Global macro view', icon: '◍' },
    { to: '/spy', label: 'What moved the indexes', icon: '◒' },
  ] },
  { title: '2. Industries', items: [
    { to: '/industries', label: 'Industry view', icon: '▦' },
    { to: '/themes', label: 'Themes', icon: '✦' },
    { to: '/correlation', label: 'Index correlation', icon: '∿' },
  ] },
  { title: '3. Trending and news', items: [
    { to: '/trending', label: 'Trending with news', icon: '⇅' },
    { to: '/morning', label: 'Morning brief', icon: '☀' },
    { to: '/running', label: 'Running now', icon: '↗' },
    { to: '/movers', label: 'News movers', icon: '⚡' },
    { to: '/live', label: 'Live', icon: '⦿' },
  ] },
  { title: '4. Stock trades', items: [
    { to: '/', label: 'Today', end: true, icon: '◎' },
    { to: '/horizons', label: 'All ideas', icon: '⏱' },
    { to: '/ideas', label: 'My Ideas', icon: '★' },
    { to: '/research', label: 'Research', icon: '⌕' },
    { to: '/screener', label: 'Screener', icon: '≡' },
    { to: '/analyze', label: 'Analyze', icon: '☰' },
    { to: '/practice', label: 'Practice trades', icon: '$' },
  ] },
  { title: '5. Portfolio', items: [
    { to: '/portfolio', label: 'Portfolio management', icon: '◫' },
  ] },
  { title: 'Testing and records', items: [
    { to: '/library', label: 'Strategy library', icon: '❏' },
    { to: '/strategies', label: 'Strategies and lab', icon: '⚙' },
    { to: '/backtest', label: 'Backtest', icon: '◔' },
    { to: '/scorecard', label: 'Scorecard', icon: '▤' },
    { to: '/paper', label: 'Paper', icon: '✎' },
    { to: '/reports', label: 'Reports', icon: '▤' },
    { to: '/glossary', label: 'Glossary', icon: '❑' },
    { to: '/jobs', label: 'Jobs', icon: '✓' },
  ] },
]

export default function Layout() {
  const { data: meta } = useAsync(() => api.meta(), [])
  const { data: health } = useAsync(() => api.health(), [])
  const { pathname } = useLocation()
  const { data: jobs } = useAsync(() => api.jobs(), [pathname])
  const problems = jobs?.jobs.filter((j) => j.state === 'problem') ?? []

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col border-r border-gray-200 bg-white">
        <div className="px-5 py-5">
          <div className="text-[15px] font-bold text-gray-900">Agentic Trading</div>
          <div className="mt-0.5 text-xs text-gray-400">Recommendation engine</div>
        </div>
        <nav className="flex-1 space-y-1 px-3">
          {NAV.map((g) => (
            <div key={g.title} className="pb-3">
              <div className="px-3 pb-1 text-xs font-semibold text-gray-500">{g.title}</div>
              {g.note && <p className="px-3 text-xs text-gray-400">{g.note}</p>}
              {g.items.map((n) => (
                <NavLink
                  key={n.to}
                  to={n.to}
                  end={n.end}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
                      isActive ? 'bg-indigo-50 text-indigo-700' : 'text-gray-600 hover:bg-gray-50'
                    }`
                  }
                >
                  <span className="w-4 text-center text-gray-400">{n.icon}</span>
                  {n.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="border-t border-gray-100 px-5 py-4 text-[11px] leading-relaxed text-gray-400">
          {meta && (meta.vendor === 'eodhd' ? (
            <div className="mb-1 inline-flex items-center rounded bg-emerald-50 px-1.5 py-0.5 font-medium text-emerald-700">
              Market data · EODHD
            </div>
          ) : (
            <div className="mb-1 inline-flex items-center rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-800">
              Synthetic demo data
            </div>
          ))}
          {meta && (
            <div className="tnum mt-1">
              {meta.history_range}
              <br />vendor: {meta.vendor}
            </div>
          )}
        </div>
      </aside>

      <main className="flex-1 overflow-x-hidden px-8 py-8">
        <div className="mx-auto max-w-6xl">
          {health?.status === 'critical' && (
            <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
              <div className="font-semibold">Data health check failed for {health.as_of} — today's ideas were not rebuilt; you are seeing the previous session's.</div>
              <ul className="mt-1 list-disc pl-5 text-xs">
                {health.findings.filter((f) => f.severity === 'critical').slice(0, 5).map((f, i) => (
                  <li key={i}>{f.table}.{f.column}: {f.rule} — {f.detail}</li>
                ))}
              </ul>
            </div>
          )}
          {problems.length > 0 && pathname !== '/jobs' && (
            <div role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
              <span className="font-semibold">{problems.length === 1 ? '1 job needs attention' : `${problems.length} jobs need attention`}: </span>
              {problems.map((p) => p.job).join(', ')}. <Link to="/jobs" className="font-medium underline">See details</Link>
            </div>
          )}
          {pathname !== '/jobs' && <SessionNote page={pathname.slice(1).split('/')[0] || 'today'} />}
          <Outlet />
        </div>
      </main>
    </div>
  )
}
