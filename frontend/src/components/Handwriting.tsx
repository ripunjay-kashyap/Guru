import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { MathText } from './MathText'

/** How long the board takes to write a line. Short enough that the student gets the pen within a few seconds. */
export const writingTime = (text: string) => Math.min(900, 280 + text.replace(/\\[a-zA-Z]+|[{}$\s]/g, '').length * 26)

/** When each of several lines starts being written, one after the other. */
export function startTimes(lines: string[], from = 0): number[] {
  return lines.map((_, i) => lines.slice(0, i).reduce((at, line) => at + writingTime(line) + 130, from))
}

export function Written({ children, delay = 0, className = '' }: { children: string; delay?: number; className?: string }) {
  return (
    <span className={`written inline-block ${className}`} style={{ '--delay': `${delay}ms`, '--time': `${writingTime(children)}ms` } as CSSProperties}>
      <MathText>{children}</MathText>
    </span>
  )
}

/** Writes out whatever is still being written. The browser knows what is running, so nothing has to keep count. */
export function finishWriting(board: HTMLElement | null) {
  board?.getAnimations({ subtree: true }).forEach((animation) => {
    if (animation.effect?.getTiming().iterations !== Infinity) animation.finish()
  })
}

/** A pen circle drawn around its content, the way a teacher rings a mistake. */
export function Circled({ on, children }: { on: boolean; children: ReactNode }) {
  const box = useRef<HTMLSpanElement>(null)
  const [size, setSize] = useState<{ w: number; h: number } | null>(null)
  useLayoutEffect(() => {
    if (!on || !box.current) return
    const measure = () => box.current && setSize({ w: box.current.offsetWidth, h: box.current.offsetHeight })
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(box.current)
    return () => observer.disconnect()
  }, [on])
  return (
    <span ref={box} className="relative inline-block">
      {children}
      {on && size && (
        <svg aria-hidden className="pointer-events-none absolute inset-0 size-full overflow-visible">
          <path d={ring(size.w, size.h)} fill="none" strokeLinecap="round" strokeWidth={2.6} pathLength={1} className="pen-stroke stroke-red" />
        </svg>
      )}
    </span>
  )
}

/** An oval that does not quite meet where it started, because a hand drew it. */
function ring(w: number, h: number) {
  const [x, y, rx, ry] = [w / 2, h / 2, w / 2 + 14, h / 2 + 5]
  return `M${x - rx * 0.55} ${y - ry * 0.95}C${x + rx * 0.3} ${y - ry * 1.25} ${x + rx * 1.08} ${y - ry * 0.75} ${x + rx} ${y + ry * 0.1}C${x + rx * 0.92} ${y + ry * 1.05} ${x - rx * 0.5} ${y + ry * 1.25} ${x - rx * 0.93} ${y + ry * 0.4}C${x - rx * 1.15} ${y - ry * 0.35} ${x - rx * 0.6} ${y - ry * 1.1} ${x + rx * 0.05} ${y - ry * 1.12}`
}
