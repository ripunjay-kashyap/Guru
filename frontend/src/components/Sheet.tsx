import { ChevronDown } from 'lucide-react'
import { useId, useState, type ReactNode } from 'react'
import { useLanguage } from '../lib/language'
import type { Evidence, Mark } from '../lib/types'
import { Board, type PenColor } from './Board'
import { Latex, MathText } from './MathText'

const TICK = 'M3 13.5c2 1.200 3.400 2.900 4.600 5.500C9.800 12.500 13.800 8 21 4'
const CROSS = ['M5 4.500c4 4.500 8.500 9.500 14 15', 'M19 4c-5 4.500-9.500 10-14 16']

/** The teacher's mark. Each state has its own shape, so colour is never the only difference. */
export function PenMark({ mark, delay = 0 }: { mark: Mark; delay?: number }) {
  const common = { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round', pathLength: 1 } as const
  const style = { '--delay': `${delay}ms` } as React.CSSProperties
  return (
    <svg aria-hidden viewBox="0 0 24 24" className="size-6 shrink-0 overflow-visible" style={style}>
      {mark === 'right' && <path d={TICK} {...common} className="pen-stroke stroke-green" strokeWidth={2.6} />}
      {mark === 'wrong' &&
        CROSS.map((d) => <path key={d} d={d} {...common} className="pen-stroke stroke-red" strokeWidth={2.8} />)}
      {mark === 'carried' && <path d="M8 4v9c0 2.500 1 3.500 3.500 3.500H18M14.500 13l3.700 3.500-3.700 3.500" {...common} className="pen-stroke stroke-ink-3" strokeWidth={2} />}
      {(mark === 'after_error' || mark === 'unchecked') && (
        <path d="M7 12h10" {...common} className="pen-stroke stroke-ink-3" strokeWidth={2.2} />
      )}
    </svg>
  )
}

export interface SheetLine {
  text: string
  mark: Mark | null
  evidence?: Evidence[]
}

interface SheetProps {
  lines: SheetLine[]
  /** Written in red pen under the first wrong line. */
  note?: ReactNode
  animate?: boolean
  label: string
}

/** The student's working, marked on the whiteboard. */
export function Sheet({ lines, note, animate, label }: SheetProps) {
  const marked = lines.filter((line) => line.mark !== null)
  const pen: PenColor = marked.some((line) => line.mark === 'wrong')
    ? 'red'
    : marked.length > 0 && marked.every((line) => line.mark === 'right')
      ? 'green'
      : 'blue'
  return (
    <Board pen={pen}>
      <ol aria-label={label}>
        {lines.map((line, i) => (
          <Line key={i} number={i + 1} line={line} delay={animate ? i * 140 : 0} note={line.mark === 'wrong' ? note : undefined} />
        ))}
      </ol>
    </Board>
  )
}

function Line({ number, line, delay, note }: { number: number; line: SheetLine; delay: number; note?: ReactNode }) {
  const { t } = useLanguage()
  const [open, setOpen] = useState(false)
  const panel = useId()
  const { mark, evidence } = line
  const names: Record<Mark, string> = {
    right: t.markRight,
    wrong: t.markWrong,
    carried: t.markCarried,
    after_error: t.markAfter,
    unchecked: t.markUnchecked,
  }
  return (
    <li className={`border-b border-rule last:border-b-0 ${mark === 'wrong' ? 'bg-red-wash/60' : ''}`}>
      <div className="grid min-h-14 grid-cols-[3.25rem_minmax(0,1fr)_auto] items-center">
        <span aria-hidden className="text-center text-[0.9375rem] text-ink-3 tabular-nums">
          {number}
        </span>
        <div className="math-scroll py-3 pr-2 pl-4 font-hand text-xl text-blue">
          <span className="sr-only">{t.lineN(number)}: </span>
          <MathText>{line.text}</MathText>
        </div>
        {mark && !evidence && (
          <span className="px-4">
            <PenMark mark={mark} delay={delay} />
            <span className="sr-only">{names[mark]}</span>
          </span>
        )}
        {mark && evidence && (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={panel}
            title={`${names[mark]}. ${open ? t.hideCheck : t.howChecked}`}
            onClick={() => setOpen(!open)}
            className="pressable mr-2 flex items-center gap-1 rounded-lg py-2 pr-1.5 pl-2.5 text-ink-3 hover:bg-sunk hover:text-ink"
          >
            <PenMark mark={mark} delay={delay} />
            <span className="sr-only">
              {t.lineN(number)}: {names[mark]}. {open ? t.hideCheck : t.howChecked}
            </span>
            <ChevronDown aria-hidden className={`size-4 transition-transform duration-200 ease-out ${open ? 'rotate-180' : ''}`} />
          </button>
        )}
      </div>
      {note && (
        <div className="animate-rise pr-4 pb-4 pl-[4.25rem] font-hand text-xl leading-snug font-bold text-red" style={{ '--delay': `${delay + 350}ms` } as React.CSSProperties}>
          {note}
        </div>
      )}
      {evidence && mark && (
        <div id={panel} hidden={!open} className="pb-4 pl-[4.25rem] pr-4">
          <div className="rounded-lg bg-sunk px-4 py-3 text-[0.9375rem]">
            <p className="font-semibold">{names[mark]}</p>
            {evidence.length === 0 ? (
              <p className="mt-1 text-ink-2">{t.evidence.none}</p>
            ) : (
              <ul className="mt-2 space-y-3">
                {evidence.map((item, i) => (
                  <EvidenceItem key={i} item={item} />
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </li>
  )
}

function EvidenceItem({ item }: { item: Evidence }) {
  const { t } = useLanguage()
  const { point, left, right, row, column } = item.details
  const dictionary: Record<string, string> = t.evidence
  const key = item.verdict === 'unknown' ? 'unknown' : item.code === 'identity' && item.method === 'symbolic' ? 'identitySymbolic' : item.code
  const tested = point && Object.entries(point).map(([name, value]) => `${name} = ${value}`).join(', ')
  return (
    <li>
      {item.read_as && (
        <div className="math-scroll flex items-baseline gap-2">
          <span className="shrink-0 text-ink-3">{t.readAs}</span>
          <Latex>{item.read_as}</Latex>
        </div>
      )}
      <p className={item.verdict === 'fail' ? 'text-red' : 'text-ink-2'}>{dictionary[key] ?? dictionary.unknown}</p>
      {row !== undefined && column !== undefined && <p className="text-ink-2">{t.matrixEntry(row, column)}</p>}
      {item.verdict === 'fail' && left !== undefined && right !== undefined && (
        <p className="text-ink-2 tabular-nums">
          {tested ? `${t.testedWith(tested)}: ` : ''}
          {t.leftSide} {left}, {t.rightSide} {right}
        </p>
      )}
    </li>
  )
}
