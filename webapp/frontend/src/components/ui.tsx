import type { ReactNode } from 'react'

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-xl bg-white shadow-[0_1px_3px_rgba(0,0,0,0.1)] ${className}`}>
      {children}
    </div>
  )
}

export function PageHeader({ title, subtitle, children }: {
  title: string; subtitle?: string; children?: ReactNode
}) {
  return (
    <div className="mb-6 flex items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-gray-500">{subtitle}</p>}
      </div>
      {children && <div className="flex items-center gap-3">{children}</div>}
    </div>
  )
}

export function Stat({ label, value, sub, tone = 'default' }: {
  label: string; value: ReactNode; sub?: ReactNode
  tone?: 'default' | 'good' | 'bad'
}) {
  const toneCls = tone === 'good' ? 'text-emerald-600' : tone === 'bad' ? 'text-red-600' : 'text-gray-900'
  return (
    <Card className="p-5">
      <div className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</div>
      <div className={`tnum mt-2 text-2xl font-semibold ${toneCls}`}>{value}</div>
      {sub && <div className="tnum mt-1 text-xs text-gray-400">{sub}</div>}
    </Card>
  )
}

export function Badge({ children, tone = 'gray' }: {
  children: ReactNode; tone?: 'gray' | 'green' | 'red' | 'amber' | 'indigo'
}) {
  const tones: Record<string, string> = {
    gray: 'bg-gray-100 text-gray-700',
    green: 'bg-emerald-100 text-emerald-700',
    red: 'bg-red-100 text-red-700',
    amber: 'bg-amber-100 text-amber-800',
    indigo: 'bg-indigo-100 text-indigo-700',
  }
  return (
    <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>
      {children}
    </span>
  )
}

export function DirectionBadge({ dir }: { dir: string }) {
  if (dir === 'BUY') return <Badge tone="green">BUY</Badge>
  if (dir === 'SELL') return <Badge tone="red">SELL</Badge>
  return <Badge tone="gray">HOLD</Badge>
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-12 text-gray-400">
      <div className="h-5 w-5 animate-spin rounded-full border-2 border-gray-300 border-t-indigo-600" />
      <span className="text-sm">{label}</span>
    </div>
  )
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
      <span className="font-semibold">Error:</span> {message}
    </div>
  )
}

export function Empty({ message }: { message: string }) {
  return <div className="py-12 text-center text-sm text-gray-400">{message}</div>
}

export function Button({ children, onClick, disabled, variant = 'primary', type = 'button' }: {
  children: ReactNode; onClick?: () => void; disabled?: boolean
  variant?: 'primary' | 'secondary'; type?: 'button' | 'submit'
}) {
  const base = 'inline-flex items-center justify-center rounded-lg px-4 py-2 text-sm font-medium transition-all disabled:opacity-50 disabled:cursor-not-allowed'
  const styles = variant === 'primary'
    ? 'bg-indigo-600 text-white shadow-[0_1px_3px_rgba(0,0,0,0.1)] hover:bg-indigo-700'
    : 'border border-gray-300 bg-white text-gray-700 hover:bg-gray-50'
  return (
    <button type={type} onClick={onClick} disabled={disabled} className={`${base} ${styles}`}>
      {children}
    </button>
  )
}
