import type { Headline } from '../lib/api'
import { Badge } from './ui'

export function Spark({ values, tone = '#dc2626' }: { values: number[]; tone?: string }) {
  if (values.length < 2) return null
  const lo = Math.min(...values)
  const span = Math.max(...values) - lo || 1
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 88 + 2},${26 - ((v - lo) / span) * 24}`)
  const [x, y] = pts[pts.length - 1].split(',')
  return (
    <svg width="92" height="28" role="img" aria-label="Price over the last 30 sessions">
      <polyline points={pts.join(' ')} fill="none" stroke="#6b7280" strokeWidth="1.5" strokeLinejoin="round" />
      <circle cx={x} cy={y} r="2.5" fill={tone} />
    </svg>
  )
}

export function News({ h }: { h: Omit<Headline, 'takeover'> & { takeover?: boolean } }) {
  const when = new Date(h.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
  return (
    <div className="mt-1 text-xs text-gray-500">
      <span className="text-gray-400">{when}: </span>
      {/^https?:/.test(h.link)
        ? <a href={h.link} target="_blank" rel="noreferrer" className="hover:text-indigo-700 hover:underline">{h.title}</a>
        : h.title}
      {h.takeover && <span className="ml-1.5" title="A stock being bought trades on the deal, not on its trend"><Badge tone="amber">takeover news</Badge></span>}
    </div>
  )
}
