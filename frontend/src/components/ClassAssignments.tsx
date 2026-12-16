import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, Plus, Trash2 } from 'lucide-react'
import { useId, useState, type SyntheticEvent } from 'react'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import type { AssignmentResult, AssignmentState, TeacherAssignment } from '../lib/types'
import { Chip, Count, DueChip, type Tone } from './dashboard'
import { MathText } from './MathText'
import { Button, Confirm, Dialog, ErrorNote, Field, LoadFailure, Loading, Skeleton } from './ui'

const STATE_TONE: Record<AssignmentState, Tone | 'blue'> = {
  todo: 'muted',
  started: 'blue',
  explain: 'blue',
  done: 'green',
}

/** Assignments the teacher has set for this class, with per-student progress and results. */
export function ClassAssignments({ classId }: { classId: string }) {
  const { t } = useLanguage()
  const [creating, setCreating] = useState(false)
  const [withdrawing, setWithdrawing] = useState<TeacherAssignment | null>(null)
  const client = useQueryClient()
  const assignments = useQuery({
    queryKey: ['class-assignments', classId],
    queryFn: () => api.classAssignments(classId),
    staleTime: 0,
  })
  const withdraw = useMutation({
    mutationFn: (id: string) => api.withdrawAssignment(classId, id),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['class-assignments', classId] })
      void client.invalidateQueries({ queryKey: ['overview'] })
      setWithdrawing(null)
    },
  })
  const items = assignments.data

  return (
    <section aria-labelledby="assignments" className="mt-8">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <h2 id="assignments" className="text-2xl">
            {t.assignments}
          </h2>
          {items && items.length > 0 && <Count>{items.length}</Count>}
        </div>
        <Button onClick={() => setCreating(true)}>
          <Plus aria-hidden className="size-4" />
          {t.setProblem}
        </Button>
      </div>

      {assignments.error && !items && <LoadFailure error={assignments.error} retry={() => void assignments.refetch()} />}
      {assignments.isPending && (
        <Loading>
          <Skeleton className="h-32" />
        </Loading>
      )}
      {items && items.length === 0 && <p className="card px-5 py-6 text-ink-2">{t.noAssignmentsTeacher}</p>}
      {items && items.length > 0 && (
        <ul className="space-y-4">
          {items.map((item) => (
            <AssignmentCard key={item.id} item={item} onWithdraw={() => setWithdrawing(item)} />
          ))}
        </ul>
      )}

      <SetProblemDialog classId={classId} open={creating} onClose={() => setCreating(false)} />
      <Confirm
        open={withdrawing !== null}
        onClose={() => setWithdrawing(null)}
        title={t.withdrawTitle(withdrawing?.title ?? '')}
        body={t.withdrawBody}
        action={t.withdraw}
        busy={withdraw.isPending}
        error={withdraw.error}
        onConfirm={() => withdrawing && withdraw.mutate(withdrawing.id)}
      />
    </section>
  )
}

function AssignmentCard({ item, onWithdraw }: { item: TeacherAssignment; onWithdraw: () => void }) {
  const { t, pick } = useLanguage()
  const [expanded, setExpanded] = useState(false)
  const total = item.results.length
  const done = item.results.filter((row) => row.state === 'done').length
  const explained = item.results.filter((row) => row.understood).length
  const stateLabel: Record<AssignmentState, string> = {
    todo: t.stateTodo,
    started: t.stateStarted,
    explain: t.stateExplain,
    done: t.stateDone,
  }
  const howItWent = (row: AssignmentResult) =>
    row.understood ? t.wentExplained : row.misconception ? pick(row.misconception) : row.outcome === 'correct' ? t.wentRight : '–'

  return (
    <li className="card overflow-hidden">
      <div className="p-5">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
          <DueChip day={item.due_on} done={false} />
          {total > 0 && <span className="text-sm font-medium text-ink-2">{t.doneCount(done, total)}</span>}
          {explained > 0 && <span className="text-sm text-ink-3">{t.explainedCount(explained)}</span>}
        </div>
        <h3 className="mt-2 text-lg">{item.title}</h3>
        <p className="math-scroll mt-1 whitespace-pre-line text-ink-2">
          <MathText>{item.problem_text}</MathText>
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {total > 0 && (
            <Button variant="secondary" small aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
              {expanded ? t.hideResults : t.showResults}
              <ChevronDown aria-hidden className={`size-4 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} />
            </Button>
          )}
          <Button
            variant="quiet"
            small
            onClick={onWithdraw}
            aria-label={t.withdrawLabel(item.title)}
            className="ml-auto text-ink-3 hover:bg-red-wash hover:text-red"
          >
            <Trash2 aria-hidden className="size-4" />
            {t.withdraw}
          </Button>
        </div>
      </div>

      {expanded && total > 0 && (
        <div className="overflow-x-auto border-t border-rule bg-sunk/40">
          <table className="w-full min-w-md text-left">
            <thead className="text-[0.9375rem] text-ink-3">
              <tr className="border-b border-line [&>th]:px-4 [&>th]:py-2.5 [&>th]:font-normal [&>th:first-child]:pl-5">
                <th scope="col">{t.colName}</th>
                <th scope="col">{t.colState}</th>
                <th scope="col" className="text-right">{t.colTries}</th>
                <th scope="col" className="text-right">{t.colHints}</th>
                <th scope="col">{t.colHow}</th>
              </tr>
            </thead>
            <tbody>
              {item.results.map((row) => (
                <tr key={row.student_id} className="border-b border-rule last:border-b-0 [&>td]:px-4 [&>td]:py-3 [&>th]:py-3 [&>th]:pr-4 [&>th]:pl-5">
                  <th scope="row" className="font-semibold">
                    {row.name}
                  </th>
                  <td>
                    <Chip tone={STATE_TONE[row.state]}>{stateLabel[row.state]}</Chip>
                  </td>
                  <td className="text-right tabular-nums">{row.state === 'todo' ? '–' : row.tries}</td>
                  <td className="text-right tabular-nums">{row.state === 'todo' ? '–' : row.hints}</td>
                  <td className="text-ink-2">{howItWent(row)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </li>
  )
}

function SetProblemDialog({ classId, open, onClose }: { classId: string; open: boolean; onClose: () => void }) {
  const { t } = useLanguage()
  const problemId = useId()
  const client = useQueryClient()
  const [title, setTitle] = useState('')
  const [problemText, setProblemText] = useState('')
  const [dueOn, setDueOn] = useState('')
  const create = useMutation({
    mutationFn: () => api.setAssignment(classId, { title: title.trim(), problem_text: problemText.trim(), due_on: dueOn || null }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['class-assignments', classId] })
      void client.invalidateQueries({ queryKey: ['overview'] })
      setTitle('')
      setProblemText('')
      setDueOn('')
      onClose()
    },
  })
  const ready = title.trim().length >= 1 && problemText.trim().length >= 3
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (ready) create.mutate()
  }
  return (
    <Dialog open={open} onClose={onClose} title={t.setProblem}>
      <p className="text-[0.9375rem] text-ink-2">{t.setProblemBody}</p>
      <form onSubmit={submit} className="mt-4 space-y-4">
        <Field
          label={t.assignmentTitle}
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          placeholder={t.assignmentTitlePlaceholder}
          maxLength={80}
          required
        />
        <div>
          <label htmlFor={problemId} className="mb-1.5 block text-[0.9375rem] font-semibold">
            {t.assignmentProblem}
          </label>
          <textarea
            id={problemId}
            value={problemText}
            onChange={(event) => setProblemText(event.target.value)}
            placeholder={t.problemPlaceholder}
            maxLength={4000}
            rows={3}
            required
            className="field-sizing-content block w-full resize-y rounded-2xl border border-line bg-sheet px-3.5 py-2.5 text-ink transition-colors placeholder:text-ink-3 hover:border-ink-3"
          />
          {problemText.trim() && (
            <div className="mt-2 rounded-2xl border border-rule bg-sunk px-3.5 py-2.5">
              <p className="text-xs font-medium text-ink-3">{t.preview}</p>
              <p className="math-scroll mt-1 whitespace-pre-line">
                <MathText>{problemText}</MathText>
              </p>
            </div>
          )}
        </div>
        <Field type="date" label={t.dueOn} value={dueOn} onChange={(event) => setDueOn(event.target.value)} />
        <ErrorNote error={create.error} />
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="secondary" onClick={onClose}>
            {t.cancel}
          </Button>
          <Button type="submit" busy={create.isPending} disabled={!ready}>
            {t.setIt}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
