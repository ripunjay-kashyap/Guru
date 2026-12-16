import { useId } from 'react'
import { ClipboardList } from 'lucide-react'
import { useOpenAssignment } from '../lib/assignments'
import { useLanguage } from '../lib/language'
import type { AssignmentState, StudentAssignment } from '../lib/types'
import { Chip, DueChip } from './dashboard'
import { MathText } from './MathText'
import { Button, ErrorNote } from './ui'

interface Props {
  items: StudentAssignment[]
  /** Names the class on each problem, where problems from several classes are listed together. */
  classes?: { id: string; name: string }[]
}

/** Problems from a teacher, each with the one thing to do next. */
export function Assigned({ items, classes }: Props) {
  const { t } = useLanguage()
  const base = useId()
  const open = useOpenAssignment()
  const action: Record<AssignmentState, string> = { todo: t.solveIt, started: t.carryOn, explain: t.takeRedPen, done: t.lookAgain }
  const state: Partial<Record<AssignmentState, string>> = { started: t.stateStarted, explain: t.stateExplain }
  return (
    <>
      <ErrorNote error={open.error} className="mb-3" />
      <ul className="card divide-y divide-rule overflow-hidden">
        {items.map((item) => (
          <li key={item.id} className="flex flex-wrap items-center gap-x-4 gap-y-3 px-5 py-4">
            <span aria-hidden className="grid size-11 shrink-0 place-items-center rounded-2xl bg-sunk text-ink-2 ring-1 ring-line max-sm:hidden">
              <ClipboardList className="size-5" />
            </span>
            <div className="min-w-0 flex-1 basis-64">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <DueChip day={item.due_on} done={item.state === 'done'} />
                {state[item.state] && <Chip tone="blue">{state[item.state]}</Chip>}
                <span className="text-sm text-ink-3">{classes?.find((one) => one.id === item.class_id)?.name}</span>
              </div>
              <h3 id={`${base}-${item.id}`} className="mt-1.5 text-[1.0625rem]">
                {item.title}
              </h3>
              <p className="line-clamp-2 text-ink-2">
                <MathText>{item.problem_text}</MathText>
              </p>
            </div>
            <Button
              variant={item.state === 'done' ? 'secondary' : 'primary'}
              onClick={() => open.mutate(item.id)}
              busy={open.isPending && open.variables === item.id}
              disabled={open.isPending}
              aria-describedby={`${base}-${item.id}`}
            >
              {action[item.state]}
            </Button>
          </li>
        ))}
      </ul>
    </>
  )
}
