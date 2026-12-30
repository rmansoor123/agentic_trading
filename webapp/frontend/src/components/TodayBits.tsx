import type { ReactNode } from 'react'
import type { TodayMoves } from '../lib/api'
import { pct, tone } from '../lib/macro'
import { clock, todayName } from '../lib/useToday'

/** Says what the Today figures are, or why there are none. */
export function TodayNote({ t }: { t: TodayMoves | null }) {
  if (!t) return null
  if (!t.on) return <p className="text-xs text-gray-500">No live prices now. {t.why}.</p>
  return <p className="text-xs text-gray-600"><b className="font-semibold text-gray-800">{todayName(t)}</b> is each move since the last close, read {clock(new Date(t.read_at!).getTime() / 1000)} and again every minute. Everything else on this page was built before the open.</p>
}

export function TodayMove({ t, id }: { t: TodayMoves | null; id: string }) {
  const v = t?.values[id]
  if (!v) return null
  return <span title={clock(v.at)}>{todayName(t).toLowerCase()} <span className={`font-semibold ${tone(v.move)}`}>{pct(v.move)}</span></span>
}

export function plainReason(label: string): string {
  return label === 'Other story' ? 'No clear reason; latest story' : label === 'Reason given in the news' ? 'Headline about the move' : label
}

export function Why({ label, children }: { label: string; children: ReactNode }) {
  return <p className="mt-1 text-sm text-gray-800"><span className="text-xs font-semibold text-gray-500">{label}: </span>{children}</p>
}
