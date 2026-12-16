import type { ReactNode } from 'react'
import { today } from '../lib/assignments'
import { useLanguage } from '../lib/language'

export type Tone = 'green' | 'red' | 'muted'

const TONE: Record<Tone, string> = { green: 'text-green', red: 'text-red', muted: 'text-ink-3' }

interface KpiProps {
  icon: ReactNode
  value: number
  label: string
  note: string
  tone: Tone
}

export function Kpis({ children }: { children: ReactNode }) {
  return <dl className="grid grid-cols-2 gap-3 sm:gap-4 @4xl/main:grid-cols-4">{children}</dl>
}

export function Kpi({ icon, value, label, note, tone }: KpiProps) {
  return (
    <div className="card flex flex-col p-4 sm:p-5">
      <span aria-hidden className="mb-4 grid size-9 place-items-center rounded-xl bg-sunk text-ink-2 ring-1 ring-line [&>svg]:size-4">
        {icon}
      </span>
      <dt className="order-1 mt-0.5 text-[0.9375rem] font-medium text-ink-2">{label}</dt>
      <dd className="text-3xl font-semibold tracking-tight tabular-nums">{value}</dd>
      <dd className={`order-2 text-sm font-medium ${TONE[tone]}`}>{note}</dd>
    </div>
  )
}

interface PanelProps {
  title: string
  id: string
  count?: number
  action?: ReactNode
  children: ReactNode
  className?: string
}

export function Panel({ title, id, count, action, children, className = '' }: PanelProps) {
  return (
    <section aria-labelledby={id} className={`card flex min-w-0 flex-col p-5 ${className}`}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 id={id} className="text-lg">
          {title}
        </h2>
        {count ? <Count>{count}</Count> : action}
      </div>
      {children}
    </section>
  )
}

export function Count({ children }: { children: ReactNode }) {
  return <span className="rounded-full border border-line bg-sheet px-2.5 py-0.5 text-sm font-medium text-ink-2 tabular-nums">{children}</span>
}

export function Empty({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <div className="grid flex-1 place-items-center py-8 text-center text-ink-3">
      <div className="max-w-xs space-y-2 [&>svg]:mx-auto [&>svg]:size-5">
        {icon}
        <p>{children}</p>
      </div>
    </div>
  )
}

export function Chip({ tone, children }: { tone: Tone | 'blue'; children: ReactNode }) {
  const style = { green: 'bg-green-wash text-green', red: 'bg-red-wash text-red', blue: 'bg-blue-wash text-blue', muted: 'bg-pen-wash text-ink' }[tone]
  return <span className={`inline-flex shrink-0 rounded-full px-2.5 py-0.5 text-sm font-semibold ${style}`}>{children}</span>
}

/** Red only while it still matters: a finished problem is never late. */
export function DueChip({ day, done }: { day: string | null; done: boolean }) {
  const { t, date } = useLanguage()
  if (done) return <Chip tone="green">{t.stateDone}</Chip>
  if (!day) return <Chip tone="muted">{t.noDueDate}</Chip>
  const when = date(`${day}T00:00`)
  const text = when.charAt(0).toLowerCase() + when.slice(1)
  return <Chip tone={day <= today() ? 'red' : 'muted'}>{day < today() ? t.wasDue(text) : t.due(text)}</Chip>
}

const BANNERS = [
  'from-[#1D1D1F] via-[#2A2D38] to-[#3B4256]',
  'from-[#1B365D] via-[#244A7A] to-[#2F629B]',
  'from-[#1B4332] via-[#245943] to-[#2F7054]',
]

export const initials = (name: string) =>
  name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => Array.from(word)[0] ?? '')
    .join('')
    .toUpperCase()

export function Avatar({ name, className = 'size-9 text-sm' }: { name: string; className?: string }) {
  return (
    <span aria-hidden className={`grid shrink-0 place-items-center rounded-full bg-pen font-semibold text-on-pen ${className}`}>
      {initials(name)}
    </span>
  )
}

export function bannerClass(index: number) {
  return `bg-linear-to-br text-white ${BANNERS[Math.max(0, index) % BANNERS.length] ?? ''}`
}

/** `index` is the place of the class in its list, so that a class keeps its colour on every page. */
export function Banner({ index, children, className = '' }: { index: number; children: ReactNode; className?: string }) {
  return (
    <div className={`relative overflow-hidden ${bannerClass(index)} ${className}`}>
      <div aria-hidden className="pointer-events-none absolute -top-8 -right-6 size-32 rounded-full bg-white/10" />
      <div aria-hidden className="pointer-events-none absolute -right-10 -bottom-10 size-28 rounded-full bg-white/5" />
      <div className="relative">{children}</div>
    </div>
  )
}
