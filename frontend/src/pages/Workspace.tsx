import { useMutation } from '@tanstack/react-query'
import { BadgeCheck, CircleCheck, CircleHelp, CircleX, Lightbulb, LockKeyhole, Pencil, SendHorizontal } from 'lucide-react'
import { useEffect, useRef, useState, type SyntheticEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'
import { Latex, MathText } from '../components/MathText'
import { ProblemCard } from '../components/ProblemCard'
import { Sheet } from '../components/Sheet'
import { Button, buttonClass, ErrorNote, Segmented, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import type { AttemptVerdict, Turn, Worksheet } from '../lib/types'
import { Review } from './Review'

interface Props {
  worksheet: Worksheet
  onChange: (worksheet: Worksheet) => void
}

const isFinished = (worksheet: Worksheet) => worksheet.status === 'solved' || worksheet.status === 'revealed'

export function Workspace({ worksheet, onChange }: Props) {
  const { t, pick } = useLanguage()
  const [editing, setEditing] = useState(false)
  if (editing) return <Review worksheet={worksheet} onChange={onChange} onCancel={() => setEditing(false)} />

  return (
    <div className="grid items-start gap-x-10 gap-y-8 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <div className="lg:sticky lg:top-6">
        <ProblemCard worksheet={worksheet} />
        <div className="mt-5">
          <Sheet lines={worksheet.steps} note={pick(worksheet.headline)} animate label={t.yourWorking} />
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <p className="flex items-center gap-1.5 text-[0.9375rem] text-ink-2">
            {worksheet.verified ? <BadgeCheck aria-hidden className="size-5 text-green" /> : <CircleHelp aria-hidden className="size-5" />}
            {worksheet.verified ? t.verifiedBadge : t.opinionBadge}
          </p>
          {worksheet.status === 'tutoring' && (
            <Button variant="quiet" small onClick={() => setEditing(true)}>
              <Pencil aria-hidden className="size-4" />
              {t.editWorking}
            </Button>
          )}
        </div>
      </div>
      <Tutor worksheet={worksheet} onChange={onChange} />
    </div>
  )
}

function Tutor({ worksheet, onChange }: Props) {
  const { t, pick, language } = useLanguage()
  const [mode, setMode] = useState<'try' | 'ask'>('try')
  const [text, setText] = useState('')
  const finished = isFinished(worksheet)
  const asking = finished || mode === 'ask'

  const send = useMutation({
    mutationFn: (message: string) => (asking ? api.ask : api.attempt)(worksheet.id, message, language),
    onSuccess: (next) => {
      onChange(next)
      setText('')
    },
  })
  const hint = useMutation({ mutationFn: () => api.hint(worksheet.id, worksheet.hints_used + 1), onSuccess: onChange })
  const reveal = useMutation({ mutationFn: () => api.reveal(worksheet.id), onSuccess: onChange })
  const pending = send.isPending ? send.variables : null
  const lastVerdict = worksheet.turns.findLast((turn) => turn.meta.verdict)?.meta.verdict
  const onTrack = lastVerdict ? lastVerdict === 'step_ok' : worksheet.outcome === 'unfinished'

  const end = useRef<HTMLDivElement>(null)
  const seen = useRef(worksheet.turns.length)
  useEffect(() => {
    // Follow the conversation as it grows, but leave the page alone when it first opens.
    if (worksheet.turns.length > seen.current || pending) end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    seen.current = worksheet.turns.length
  }, [worksheet.turns.length, pending])

  const title = worksheet.outcome === 'correct' ? t.correctHeadline : worksheet.status === 'solved' ? t.solvedHeadline : worksheet.outcome === 'unfinished' ? t.unfinishedHeadline : t.tutor
  return (
    <section aria-label={t.tutor}>
      <h1 className="text-2xl sm:text-3xl">{title}</h1>
      {worksheet.outcome !== 'error' && worksheet.headline && <p className="mt-2 text-lg font-medium">{pick(worksheet.headline)}</p>}
      <p className="mt-2 text-lg text-ink-2">
        <MathText>{pick(worksheet.why)}</MathText>
      </p>
      {!worksheet.verified && worksheet.outcome === 'error' && <p className="mt-3 rounded-lg bg-marker/30 px-3.5 py-2.5 text-[0.9375rem]">{t.opinionBody}</p>}

      {(worksheet.turns.length > 0 || pending) && (
        <ol aria-live="polite" className="mt-6 space-y-4">
          {worksheet.turns.map((turn) => (
            <TurnItem key={turn.id} turn={turn} total={worksheet.hints_total} />
          ))}
          {pending && (
            <>
              <Bubble>
                <MathText>{pending}</MathText>
              </Bubble>
              <li className="flex items-center gap-2 text-ink-2">
                <Spinner className="size-4 text-pen" />
                {t.thinking}
              </li>
            </>
          )}
        </ol>
      )}

      {finished && <Solution worksheet={worksheet} reveal={reveal} />}

      <div ref={end} className="mt-6 scroll-mb-6">
        {!finished && (
          <Segmented
            label={t.tutor}
            value={mode}
            onChange={setMode}
            className="mb-3 flex"
            small
            options={[
              { value: 'try', label: t.tabTry },
              { value: 'ask', label: t.tabAsk },
            ]}
          />
        )}
        <Composer
          value={text}
          onChange={setText}
          asking={asking}
          placeholder={asking ? t.questionPlaceholder : onTrack ? t.attemptPlaceholderNext : t.attemptPlaceholder}
          busy={send.isPending}
          onSend={() => send.mutate(text.trim())}
        />
        <ErrorNote error={send.error ?? hint.error ?? (finished ? null : reveal.error)} className="mt-3" />
      </div>

      {!finished && <Help worksheet={worksheet} hint={hint} reveal={reveal} />}
      {finished && <NextUp worksheet={worksheet} />}
    </section>
  )
}

interface Action {
  mutate: () => void
  isPending: boolean
  error: unknown
}

function Help({ worksheet, hint, reveal }: { worksheet: Worksheet; hint: Action; reveal: Action }) {
  const { t } = useLanguage()
  const { hints_used, hints_total, attempts, attempts_needed, can_reveal } = worksheet
  return (
    <div className="mt-5 border-t border-line pt-5">
      <div className="flex flex-wrap gap-3">
        <Button variant="secondary" onClick={hint.mutate} busy={hint.isPending} disabled={hints_used >= hints_total}>
          <Lightbulb aria-hidden className="size-5" />
          {hints_used >= hints_total ? t.allHintsUsed : t.getHint(hints_used + 1, hints_total)}
        </Button>
        <Button variant="secondary" onClick={reveal.mutate} busy={reveal.isPending} disabled={!can_reveal} aria-describedby="unlock">
          {!can_reveal && <LockKeyhole aria-hidden className="size-4" />}
          {reveal.isPending ? t.writingSolution : t.showSolution}
        </Button>
      </div>
      <p id="unlock" className="mt-3 text-[0.9375rem] text-ink-2">
        {can_reveal ? t.unlocked : t.unlockRule(attempts_needed - attempts, hints_total - hints_used)}
      </p>
      <div className="mt-2 flex flex-wrap gap-x-6 gap-y-1.5 text-[0.9375rem] text-ink-3">
        <Pips done={attempts} total={attempts_needed} label={t.triesMade(attempts, attempts_needed)} />
        <Pips done={hints_used} total={hints_total} label={t.hintsMade(hints_used, hints_total)} />
      </div>
    </div>
  )
}

function Pips({ done, total, label }: { done: number; total: number; label: string }) {
  return (
    <span className="flex items-center gap-2">
      <span aria-hidden className="flex gap-1">
        {Array.from({ length: total }, (_, i) => (
          <span key={i} className={`size-2.5 rounded-full transition-colors duration-200 ${i < done ? 'bg-pen' : 'bg-line'}`} />
        ))}
      </span>
      {label}
    </span>
  )
}

function Composer(props: { value: string; onChange: (value: string) => void; asking: boolean; placeholder: string; busy: boolean; onSend: () => void }) {
  const { t } = useLanguage()
  const { value, asking, busy } = props
  const ready = value.trim() !== '' && !busy
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (ready) props.onSend()
  }
  return (
    <form onSubmit={submit} className="rounded-xl border border-line bg-sheet p-2 transition-colors focus-within:border-pen">
      <textarea
        aria-label={asking ? t.questionLabel : t.attemptLabel}
        // The thread already shows what is being sent. If sending fails, the draft comes back.
        value={busy ? '' : value}
        readOnly={busy}
        onChange={(event) => props.onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault()
            if (ready) props.onSend()
          }
        }}
        maxLength={1500}
        rows={2}
        placeholder={props.placeholder}
        className="field-sizing-content block max-h-48 w-full resize-none bg-transparent px-2.5 py-1.5 text-lg outline-none placeholder:text-ink-3"
      />
      <div className="flex items-end justify-between gap-3 pl-2.5">
        <div aria-hidden className="math-scroll min-h-7 min-w-0 font-hand text-lg text-ink-2">
          {!asking && !busy && value.trim() && !value.includes('\n') && <MathText>{value}</MathText>}
        </div>
        <Button type="submit" small disabled={!ready} busy={busy}>
          {asking ? t.sendQuestion : t.sendAttempt}
          {!busy && <SendHorizontal aria-hidden className="size-4" />}
        </Button>
      </div>
    </form>
  )
}

const VERDICT_ICON: Record<AttemptVerdict, ReactNode> = {
  solved: <CircleCheck aria-hidden className="size-5 text-green" />,
  step_ok: <CircleCheck aria-hidden className="size-5 text-green" />,
  wrong: <CircleX aria-hidden className="size-5 text-red" />,
  unclear: <CircleHelp aria-hidden className="size-5 text-ink-3" />,
  not_counted: <CircleHelp aria-hidden className="size-5 text-ink-3" />,
}

function Bubble({ children }: { children: ReactNode }) {
  const { t } = useLanguage()
  return (
    <li className="ml-auto w-fit max-w-[85%] rounded-xl rounded-br-sm bg-pen-wash px-4 py-2.5 whitespace-pre-line">
      <span className="sr-only">{t.you}: </span>
      <div className="math-scroll">{children}</div>
    </li>
  )
}

function TurnItem({ turn, total }: { turn: Turn; total: number }) {
  const { t, pick } = useLanguage()
  const body = <MathText>{pick(turn.text)}</MathText>
  if (turn.kind === 'attempt' || turn.kind === 'question') return <Bubble>{body}</Bubble>
  if (turn.kind === 'hint') {
    return (
      <li className="animate-rise rounded-xl bg-sheet px-4 py-3 shadow-lift">
        <p className="w-fit bg-linear-to-t from-marker from-45% to-transparent to-45% px-0.5 text-[0.9375rem] font-semibold dark:bg-none dark:text-marker">
          {t.hintN(turn.meta.level ?? 1, total)}
        </p>
        <div className="math-scroll mt-1.5">{body}</div>
      </li>
    )
  }
  const { verdict } = turn.meta
  if (!verdict) return <li className="math-scroll animate-rise max-w-[92%]">{body}</li>
  const names: Record<AttemptVerdict, string> = {
    solved: t.verdictSolved,
    step_ok: t.verdictStep,
    wrong: t.verdictWrong,
    unclear: t.verdictUnclear,
    not_counted: t.verdictNotCounted,
  }
  return (
    <li className="animate-rise max-w-[92%]">
      <p className="flex flex-wrap items-center gap-x-2">
        {VERDICT_ICON[verdict]}
        <span className="font-semibold">{names[verdict]}</span>
        {verdict !== 'not_counted' && <span className="text-[0.9375rem] text-ink-3">{turn.meta.verified ? t.checkedByAlgebra : t.notByAlgebra}</span>}
      </p>
      <div className="math-scroll mt-1">{body}</div>
    </li>
  )
}

function Solution({ worksheet, reveal }: { worksheet: Worksheet; reveal: Action }) {
  const { t, pick } = useLanguage()
  const { answers, answer_region, solution } = worksheet
  return (
    <section aria-labelledby="solution" className="mt-6 rounded-xl bg-sheet p-5 shadow-lift">
      <h2 id="solution" className="text-xl">
        {t.solution}
      </h2>
      {(answers.length > 0 || answer_region) && (
        <div className="mt-3 flex items-baseline gap-3">
          <span className="text-ink-2">{t.finalAnswer}</span>
          <div className="math-scroll text-xl">
            {answer_region && <Latex>{answer_region}</Latex>}
            {answers.map((answer) => (
              <div key={answer.symbol}>
                <Latex>{`${mentions(worksheet, answer.symbol) ? `${answer.name} = ` : ''}${answer.latex.join(String.raw`,\ `)}${answer.unit && String.raw`\,${answer.unit}`}`}</Latex>
              </div>
            ))}
          </div>
        </div>
      )}
      {solution ? (
        <>
          <ol className="mt-4 space-y-3">
            {solution.steps.map((step, i) => (
              <li key={i} className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-2">
                <span aria-hidden className="text-ink-3 tabular-nums">
                  {i + 1}
                </span>
                <div className="math-scroll">
                  <MathText>{pick(step)}</MathText>
                </div>
              </li>
            ))}
          </ol>
          <p className="mt-5 border-t border-rule pt-4">
            <span className="font-semibold">{t.takeaway}: </span>
            <MathText>{pick(solution.takeaway)}</MathText>
          </p>
        </>
      ) : (
        <>
          {reveal.error ? <ErrorNote className="mt-4">{t.solutionFailed}</ErrorNote> : null}
          <Button variant="secondary" className="mt-4" onClick={reveal.mutate} busy={reveal.isPending}>
            {reveal.isPending ? t.writingSolution : t.showSolution}
          </Button>
        </>
      )}
    </section>
  )
}

/** Some answers belong to a letter the checker made up ("T = ..."), which would only puzzle the student. */
function mentions({ problem_text, steps }: Worksheet, symbol: string) {
  const letter = new RegExp(`(?<![A-Za-z])${symbol.split('_')[0] ?? ''}(?![A-Za-z])`)
  return letter.test(problem_text) || steps.some((step) => letter.test(step.text))
}

function NextUp({ worksheet }: { worksheet: Worksheet }) {
  const { t, language } = useLanguage()
  const navigate = useNavigate()
  const practise = useMutation({
    mutationFn: () => api.practise(worksheet.id, language),
    onSuccess: (next) => void navigate(`/p/${next.id}`),
  })
  return (
    <div className="mt-6 border-t border-line pt-5">
      <p className="text-ink-2">{t.practiceBlurb}</p>
      <div className="mt-3 flex flex-wrap gap-3">
        <Button onClick={() => practise.mutate()} busy={practise.isPending}>
          {practise.isPending ? t.makingPractice : t.practiseSame}
        </Button>
        <Link to="/new" className={buttonClass('secondary')}>
          {t.anotherProblem}
        </Link>
      </div>
      <ErrorNote error={practise.error} className="mt-3" />
    </div>
  )
}
