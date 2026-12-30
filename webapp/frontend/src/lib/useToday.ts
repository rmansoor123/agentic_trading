import { useEffect } from 'react'
import { api, type TodayMoves, type TodayPage } from './api'
import { useAsync } from './useAsync'

/** Today's live moves for a page built before the open, read again every minute while it is on screen. */
export function useToday(page: TodayPage): TodayMoves | null {
  const { data, reload } = useAsync(() => api.todayMoves(page), [page])
  useEffect(() => {
    const id = setInterval(() => { if (!document.hidden) reload() }, 60_000)
    return () => clearInterval(id)
  }, [reload])
  return data
}

/** "Today", or the weekday when the last trading was on an earlier day. */
export function todayName(t: TodayMoves | null): string {
  return !t?.date || t.is_today ? 'Today' : new Date(`${t.date}T12:00:00Z`).toLocaleDateString('en-US', { weekday: 'long', timeZone: 'UTC' })
}
export function clock(at: number): string {
  return new Date(at * 1000).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) + ' PT'
}
