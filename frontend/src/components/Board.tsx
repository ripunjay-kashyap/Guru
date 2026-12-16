import type { ReactNode } from 'react'

export type PenColor = 'blue' | 'red' | 'green'

const MARKERS: { color: PenColor; body: string }[] = [
  { color: 'blue', body: 'bg-blue' },
  { color: 'red', body: 'bg-red' },
  { color: 'green', body: 'bg-green' },
]

interface BoardProps {
  pen?: PenColor | null
  header?: ReactNode
  footer?: ReactNode
  className?: string
  children: ReactNode
}

/** Shared whiteboard frame with a subtle dot grid and a marker tray at the bottom. */
export function Board({ pen = 'blue', header, footer, className = '', children }: BoardProps) {
  return (
    <div className={`card overflow-hidden ${className}`}>
      {header}
      <div className="dot-grid">{children}</div>
      {footer}
      <div aria-hidden="true" className="flex items-center justify-end gap-2.5 border-t border-rule bg-sunk/70 px-5 py-2">
        {MARKERS.map((marker) => {
          const active = pen === marker.color
          return (
            <span
              key={marker.color}
              className={`flex items-center transition-all duration-200 ease-out ${active ? '-translate-y-1.5 opacity-100 drop-shadow-sm' : 'opacity-50'}`}
            >
              <span className={`h-1.5 w-8 rounded-l-full ${marker.body}`} />
              <span className="h-1.5 w-1.5 rounded-r-full bg-ink-3" />
            </span>
          )
        })}
      </div>
    </div>
  )
}
