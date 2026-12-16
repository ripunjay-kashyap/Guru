import { useId, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { useLanguage } from '../lib/language'

interface Day {
  day: string
  count: number
}

const HEIGHT = 120

/** Groups long ranges into weeks, so that columns stay wide enough to read and point at. */
export function bucket(days: Day[], most = 45): { from: string; to: string; count: number }[] {
  const size = days.length > most ? 7 : 1
  const buckets = []
  // Count back from today, so that the newest column is always a full one.
  for (let end = days.length; end > 0; end -= size) {
    const part = days.slice(Math.max(0, end - size), end)
    const first = part[0]
    const last = part.at(-1)
    if (first && last) buckets.unshift({ from: first.day, to: last.day, count: part.reduce((sum, day) => sum + day.count, 0) })
  }
  return buckets
}

export function niceCeiling(max: number): number {
  if (max <= 4) return 4
  const power = 10 ** Math.floor(Math.log10(max))
  return [1, 2, 4, 6, 8, 10].map((step) => step * power).find((value) => value >= max) ?? max
}

export function Timeline({ days }: { days: Day[] }) {
  const { t, language } = useLanguage()
  const titleId = useId()
  const [active, setActive] = useState<number | null>(null)
  const columns = bucket(days)
  const top = niceCeiling(Math.max(0, ...columns.map((column) => column.count)))

  const locale = language === 'hi' ? 'hi-IN-u-nu-latn' : 'en-IN'
  const short = (day: string) => new Date(`${day}T00:00`).toLocaleDateString(locale, { day: 'numeric', month: 'short' })
  const span = (column: { from: string; to: string }) => (column.from === column.to ? short(column.from) : `${short(column.from)} – ${short(column.to)}`)

  const point = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const index = Math.floor(((event.clientX - box.left) / box.width) * columns.length)
    setActive(Math.min(columns.length - 1, Math.max(0, index)))
  }
  const onKeyDown = (event: KeyboardEvent) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    if (!step) return
    event.preventDefault()
    setActive((now) => Math.min(columns.length - 1, Math.max(0, (now ?? columns.length - 1) + step)))
  }
  const shown = active === null ? undefined : columns[active]
  const position = active === null ? 0 : ((active + 0.5) / columns.length) * 100

  return (
    <figure aria-labelledby={titleId}>
      <figcaption id={titleId} className="text-xl font-[650]">
        {t.mistakesPerDay}
      </figcaption>
      <div className="mt-4 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2">
        <div aria-hidden className="relative w-6 text-right text-sm text-ink-3 tabular-nums" style={{ height: HEIGHT }}>
          {[top, top / 2, 0].map((tick, i) => (
            <span key={tick} className="absolute right-0 -translate-y-1/2" style={{ top: `${i * 50}%` }}>
              {tick}
            </span>
          ))}
        </div>
        <div
          role="img"
          tabIndex={0}
          aria-label={shown ? `${span(shown)}: ${t.dayCount(shown.count)}` : t.mistakesPerDay}
          onPointerMove={point}
          onPointerDown={point}
          onPointerLeave={() => setActive(null)}
          onFocus={() => setActive((now) => now ?? columns.length - 1)}
          onBlur={() => setActive(null)}
          onKeyDown={onKeyDown}
          className="relative touch-pan-y rounded-sm"
          style={{ height: HEIGHT }}
        >
          {[0, 50, 100].map((line) => (
            <span key={line} aria-hidden className={`absolute inset-x-0 h-px ${line === 100 ? 'bg-line' : 'bg-rule'}`} style={{ top: `${line}%` }} />
          ))}
          <div aria-hidden className="absolute inset-0 flex items-end">
            {columns.map((column, i) => (
              <span key={column.from} className="flex h-full flex-1 items-end justify-center px-0.5">
                <span
                  className={`w-full max-w-8 rounded-t-lg transition-colors duration-100 ${active === i ? 'bg-pen' : active === null ? 'bg-pen/75' : 'bg-pen-wash'}`}
                  style={{ height: `${(column.count / top) * 100}%` }}
                />
              </span>
            ))}
          </div>
          {shown && (
            <div
              aria-hidden
              className="pointer-events-none absolute bottom-full z-10 mb-2 rounded-lg border border-line bg-sheet px-3 py-1.5 text-sm whitespace-nowrap text-ink shadow-lift"
              style={{ left: `${position}%`, transform: `translateX(-${position}%)` }}
            >
              <span className="font-semibold">{t.dayCount(shown.count)}</span> <span className="text-ink-3">{span(shown)}</span>
            </div>
          )}
        </div>
        <span />
        <div aria-hidden className="mt-1.5 flex justify-between text-sm text-ink-3">
          {columns[0] && <span>{short(columns[0].from)}</span>}
          {columns.length > 1 && <span>{short(columns.at(-1)?.to ?? '')}</span>}
        </div>
      </div>
      <table className="sr-only">
        <caption>{t.mistakesPerDay}</caption>
        <tbody>
          {columns
            .filter((column) => column.count > 0)
            .map((column) => (
              <tr key={column.from}>
                <th scope="row">{span(column)}</th>
                <td>{column.count}</td>
              </tr>
            ))}
        </tbody>
      </table>
    </figure>
  )
}
