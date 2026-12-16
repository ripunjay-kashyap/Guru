import { Bike, Flag } from 'lucide-react'
import { useLanguage } from '../lib/language'
import type { Balance, Reach, RoadPicture, ScalePicture, ScaleTerm } from '../lib/types'
import { Latex } from './MathText'

/** The picture beside the twin. It answers every choice: the scale tips, or the cyclist rides on past the flag. */
export function Picture({ picture, after }: { picture: ScalePicture | RoadPicture; after: Balance | Reach | null }) {
  if (picture.kind === 'scale') return <Scale balance={(after as Balance | null) ?? picture.start} />
  return <Road goal={picture.goal} reach={(after as Reach | null)?.reach ?? null} />
}

const ARM = 34
const STEEPEST = 9

function Scale({ balance }: { balance: Balance }) {
  const { t } = useLanguage()
  const angle = balance.tilt * STEEPEST
  const drop = ARM * Math.sin((angle * Math.PI) / 180)
  const label = balance.tilt === 0 ? t.scaleLevel : balance.tilt > 0 ? t.scaleRight : t.scaleLeft
  return (
    <div role="img" aria-label={label} className="@container mx-auto w-full max-w-md">
      <div className="relative h-40">
        <div className="absolute bottom-0 left-1/2 h-2 w-24 -translate-x-1/2 rounded-full bg-line" />
        <div className="absolute bottom-1 left-1/2 h-[6.6rem] w-1.5 -translate-x-1/2 rounded-full bg-line" />
        <div className="swing absolute bottom-[6.9rem] left-1/2 h-1.5 w-[68cqw] rounded-full bg-ink-3" style={{ transform: `translateX(-50%) rotate(${angle}deg)` }} />
        <div className={`absolute bottom-[6.6rem] left-1/2 size-3.5 -translate-x-1/2 rounded-full ${balance.tilt === 0 ? 'bg-green' : 'bg-red'}`} />
        <Pan terms={balance.left} side="left" drop={-drop} />
        <Pan terms={balance.right} side="right" drop={drop} />
      </div>
    </div>
  )
}

function Pan({ terms, side, drop }: { terms: ScaleTerm[]; side: 'left' | 'right'; drop: number }) {
  return (
    <div className="swing absolute bottom-10 w-[42cqw]" style={{ [side]: `${50 - ARM - 21}cqw`, transform: `translateY(${drop}cqw)` }}>
      <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute bottom-2 left-[15%] h-[4.1rem] w-[70%] stroke-ink-3">
        <path d="M50 0 0 100M50 0 100 100" fill="none" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="relative flex min-h-16 items-end justify-center gap-1.5 px-1">
        {terms.map((term) => (
          <Weight key={`${term.label}${term.lifts}`} term={term} />
        ))}
      </div>
      <div className="h-2 rounded-b-full bg-ink-3" />
    </div>
  )
}

/** Numbers are blocks, the unknown is a closed bag, and whatever is taken away is a balloon pulling upwards. */
function Weight({ term }: { term: ScaleTerm }) {
  const label = <Latex>{term.lifts ? `-${term.label}` : term.label}</Latex>
  if (term.lifts) {
    return (
      <span className="animate-rise flex flex-col items-center">
        <span className="grid h-10 min-w-10 place-items-center rounded-full border-2 border-dashed border-red bg-red-wash px-2 text-red">{label}</span>
        <span className="h-5 w-px bg-ink-3" />
      </span>
    )
  }
  return (
    <span
      className={`animate-rise grid h-10 min-w-10 place-items-center px-2 ${term.unknown ? 'rounded-t-2xl rounded-b-md bg-marker text-marker-ink' : 'rounded-xl border border-line bg-sheet text-ink shadow-xs'}`}
    >
      {label}
    </span>
  )
}

/** Where the flag stands, as a share of the road. Riding past it has to be visible. */
const GOAL_AT = 52

function Road({ goal, reach }: { goal: number; reach: number | null }) {
  const { t } = useLanguage()
  const arrived = reach === goal
  const share = reach === null ? 0 : (reach / goal) * GOAL_AT
  const label = reach === null ? t.roadStart : arrived ? t.roadArrived(reach) : reach > goal ? t.roadPast(reach) : t.roadShort(reach)
  return (
    <div role="img" aria-label={label} className="@container mx-auto w-full max-w-md">
      <div className="relative h-28 overflow-hidden rounded-2xl border border-line bg-sheet/80">
        <div className="absolute inset-x-0 bottom-0 h-9 bg-line" />
        <div className="absolute inset-x-0 bottom-4 border-t-2 border-dashed border-sheet" />
        <div className="absolute bottom-8" style={{ left: `calc(4cqw + ${GOAL_AT * 0.9}cqw + 1.6rem)` }}>
          <Flag aria-hidden className={`size-9 ${arrived ? 'fill-green text-green' : 'text-ink-2'}`} />
        </div>
        <div className="ride absolute bottom-6 left-[4cqw]" style={{ transform: `translateX(min(${share * 0.9}cqw, 95cqw - 2.5rem))` }}>
          <Bike aria-hidden className={`size-10 ${reach === null ? 'text-pen' : arrived ? 'text-green' : 'text-red'}`} />
        </div>
      </div>
      <p aria-hidden className={`mt-1.5 min-h-6 text-[0.9375rem] ${reach === null ? 'text-ink-2' : arrived ? 'text-green' : 'text-red'}`}>
        {label}
      </p>
    </div>
  )
}
