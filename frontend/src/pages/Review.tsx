import { useMutation } from '@tanstack/react-query'
import { Camera, Plus, TriangleAlert, X } from 'lucide-react'
import { useRef, useState, type SyntheticEvent, type KeyboardEvent } from 'react'
import { flushSync } from 'react-dom'
import { MathText } from '../components/MathText'
import { Photos, ProblemCard } from '../components/ProblemCard'
import { Button, buttonClass, ErrorNote, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { toEditable } from '../lib/math'
import { preparePhoto } from '../lib/photo'
import type { Worksheet } from '../lib/types'

interface Row {
  id: number
  /** What was read from the photo, kept exactly as it was until the student changes the line. */
  source: string | null
  text: string
  unsure: boolean
}

interface ReviewProps {
  worksheet: Worksheet
  onChange: (worksheet: Worksheet) => void
  onCancel?: () => void
}

/** The student confirms what was read. A misread sign would otherwise become a false accusation. */
export function Review({ worksheet, onChange, onCancel }: ReviewProps) {
  const { t } = useLanguage()
  const isPractice = worksheet.parent_id !== null && worksheet.steps.length === 0
  const lockedProblem = isPractice || worksheet.assignment !== null
  const nextId = useRef(worksheet.steps.length + 1)
  const [problemEdit, setProblemEdit] = useState<string | null>(null)
  const problem = problemEdit ?? worksheet.problem_text
  const [rows, setRows] = useState<Row[]>(() =>
    worksheet.steps.length
      ? worksheet.steps.map((step, id) => ({ id, source: step.text, text: toEditable(step.text), unsure: step.unsure }))
      : [{ id: 0, source: null, text: '', unsure: false }],
  )
  const [empty, setEmpty] = useState(false)
  const inputs = useRef(new Map<number, HTMLInputElement>())
  const steps = rows.map((row) => (row.source ?? row.text).trim()).filter(Boolean)

  const check = useMutation({ mutationFn: () => api.check(worksheet.id, problem, steps), onSuccess: onChange })
  const upload = useMutation({
    mutationFn: async (file: Blob) => api.addWorkingPhoto(worksheet.id, await preparePhoto(file)),
    onSuccess: onChange,
  })

  const edit = (id: number, text: string) => setRows((all) => all.map((row) => (row.id === id ? { ...row, source: null, text, unsure: false } : row)))
  // Rows change and focus moves in one go: what is typed right after Enter must land on the new line.
  const changeRows = (change: (all: Row[]) => Row[], focusId: number | undefined) => {
    flushSync(() => setRows(change))
    if (focusId !== undefined) inputs.current.get(focusId)?.focus()
  }
  const insertAfter = (index: number, texts: string[]) => {
    const added = texts.map((text) => ({ id: nextId.current++, source: null, text, unsure: false }))
    changeRows((all) => [...all.slice(0, index + 1), ...added, ...all.slice(index + 1)].slice(0, 30), added.at(-1)?.id)
  }
  const remove = (index: number) => {
    if (rows.length === 1) return
    changeRows((all) => all.filter((_, i) => i !== index), rows[index === 0 ? 1 : index - 1]?.id)
  }
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>, index: number) => {
    if (event.nativeEvent.isComposing) return
    if (event.key === 'Enter') {
      event.preventDefault()
      insertAfter(index, [''])
    } else if (event.key === 'Backspace' && rows[index]?.text === '' && rows.length > 1) {
      event.preventDefault()
      remove(index)
    }
  }
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    setEmpty(steps.length === 0)
    if (steps.length && problem.trim()) check.mutate()
  }

  const photos = worksheet.problem_image ?? worksheet.work_image
  const nothingRead = photos && worksheet.steps.length === 0
  const title = worksheet.assignment ? worksheet.assignment.title : isPractice ? t.practiceTitle : t.reviewTitle
  const body = nothingRead
    ? t.noWorkingFound
    : worksheet.assignment
      ? worksheet.steps.length > 0
        ? t.reviewBody
        : t.assignedBody
      : isPractice
        ? t.practiceBody
        : t.reviewBody
  return (
    <form onSubmit={submit}>
      <h1 className="text-3xl sm:text-4xl">{title}</h1>
      <p className="mt-2 max-w-2xl text-lg text-ink-2">{body}</p>
      <div className={`mt-7 grid gap-8 ${photos ? '@3xl/main:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]' : 'max-w-3xl'}`}>
        {photos && <Photos worksheet={worksheet} large />}
        <div>
          {lockedProblem ? (
            <ProblemCard worksheet={worksheet} />
          ) : (
            <div>
              <label htmlFor="problem" className="mb-1.5 block font-semibold">
                {t.theProblem}
              </label>
              <textarea
                id="problem"
                value={problemEdit ?? toEditable(worksheet.problem_text)}
                onChange={(event) => setProblemEdit(event.target.value)}
                maxLength={4000}
                required
                rows={3}
                className="field-sizing-content block w-full resize-y rounded-2xl border border-line bg-sheet px-4 py-3 hover:border-ink-3"
              />
              {problem.includes('$') && (
                <p className="math-scroll mt-2 px-1 text-lg text-ink-2">
                  <MathText>{problem}</MathText>
                </p>
              )}
            </div>
          )}

          <h2 className="mt-7 mb-2 font-semibold">{t.yourWorking}</h2>
          <ol className="ruled overflow-hidden card">
            {rows.map((row, index) => (
              <li key={row.id} className={`grid grid-cols-[3.25rem_minmax(0,1fr)_auto] items-start border-b border-rule last:border-b-0 ${row.unsure ? 'bg-marker/25' : ''}`}>
                <span aria-hidden className="pt-4 text-center text-[0.9375rem] text-ink-3 tabular-nums">
                  {index + 1}
                </span>
                <div className="min-w-0 py-2 pl-3">
                  <input
                    ref={(element) => {
                      if (element) inputs.current.set(row.id, element)
                      else inputs.current.delete(row.id)
                    }}
                    value={row.text}
                    aria-label={t.lineN(index + 1)}
                    aria-describedby={row.unsure ? `unsure-${row.id}` : undefined}
                    onChange={(event) => edit(row.id, event.target.value)}
                    onKeyDown={(event) => onKeyDown(event, index)}
                    onPaste={(event) => {
                      const lines = event.clipboardData.getData('text').split(/\r?\n/).map((line) => line.trim()).filter(Boolean)
                      if (lines.length < 2) return
                      event.preventDefault()
                      edit(row.id, row.text + (lines[0] ?? ''))
                      insertAfter(index, lines.slice(1))
                    }}
                    maxLength={600}
                    autoComplete="off"
                    autoCapitalize="off"
                    spellCheck={false}
                    className="h-10 w-full rounded-md bg-transparent px-1.5 font-mono text-[0.9375rem] focus-visible:-outline-offset-2"
                  />
                  {row.text.trim() && (
                    <div aria-hidden className="math-scroll px-1.5 pb-1.5 font-hand text-lg">
                      <MathText>{row.source ?? row.text}</MathText>
                    </div>
                  )}
                  {row.unsure && (
                    <p id={`unsure-${row.id}`} className="flex items-center gap-1.5 px-1.5 pb-1.5 text-[0.9375rem] font-medium">
                      <TriangleAlert aria-hidden className="size-4 shrink-0" />
                      {t.checkThisLine}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => remove(index)}
                  disabled={rows.length === 1}
                  aria-label={t.removeLine(index + 1)}
                  title={t.removeLine(index + 1)}
                  className="pressable m-2 grid size-9 place-items-center rounded-full text-ink-3 hover:bg-sunk hover:text-red disabled:invisible"
                >
                  <X aria-hidden className="size-4" />
                </button>
              </li>
            ))}
          </ol>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
            <Button variant="quiet" small onClick={() => insertAfter(rows.length - 1, [''])} disabled={rows.length >= 30}>
              <Plus aria-hidden className="size-4" />
              {t.addLine}
            </Button>
            {worksheet.status === 'review' && worksheet.steps.length === 0 && (
              <label className={`${buttonClass('quiet', true)} has-focus-visible:outline-2 has-focus-visible:outline-pen`}>
                {upload.isPending ? <Spinner /> : <Camera aria-hidden className="size-4" />}
                {t.useWorkingPhoto}
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="sr-only"
                  disabled={upload.isPending}
                  onChange={(event) => {
                    const file = event.target.files?.[0]
                    if (file) upload.mutate(file)
                    event.target.value = ''
                  }}
                />
              </label>
            )}
            <span className="text-[0.9375rem] text-ink-3">{t.mathTip}</span>
          </div>
          {empty && steps.length === 0 && <ErrorNote className="mt-5">{t.needWorking}</ErrorNote>}
          <ErrorNote error={check.error ?? (upload.error instanceof DOMException ? 'bad_image' : upload.error)} className="mt-5" />
          <div className="mt-7 flex flex-wrap gap-3">
            <Button type="submit" busy={check.isPending} disabled={upload.isPending}>
              {t.checkWorking}
            </Button>
            {onCancel && (
              <Button variant="secondary" onClick={onCancel}>
                {t.cancel}
              </Button>
            )}
          </div>
        </div>
      </div>
    </form>
  )
}
