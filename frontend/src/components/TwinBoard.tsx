import { useMutation } from '@tanstack/react-query'
import { LifeBuoy, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { toEditable } from '../lib/math'
import type { BoardGap, TwinBoard as Twin, Worksheet } from '../lib/types'
import { Board, type PenColor } from './Board'
import { finishWriting, startTimes, Written } from './Handwriting'
import { Latex, MathText } from './MathText'
import { Picture } from './Pictures'
import { PenMark } from './Sheet'
import { Button, ErrorNote, Spinner } from './ui'

interface Props {
  worksheet: Worksheet
  board: Twin
  onChange: (worksheet: Worksheet) => void
}

/** The line with the gap, with the latest choice written into it. */
function filled(gap: BoardGap) {
  const last = latest(gap)
  const value = last === null ? String.raw`\phantom{+}` : gap.choices[last]?.value
  return `$${gap.shown.replace(String.raw`\square`, () => String.raw`\boxed{${value}}`)}$`
}

/** The right choice once it is known, or else the last one that was tried. */
function latest(gap: BoardGap): number | null {
  const right = gap.choices.findIndex((choice) => choice.right)
  return right >= 0 ? right : (gap.picked.at(-1) ?? null)
}

/**
 * A similar problem with other numbers, worked up to the step that went wrong. The board is on top, and the one
 * thing the student can do next is always in the tray at the bottom.
 */
export function TwinBoard({ worksheet, board, onChange }: Props) {
  const { t, pick } = useLanguage()
  const [run, setRun] = useState(0)
  const paper = useRef<HTMLDivElement>(null)
  const tray = useRef<HTMLDivElement>(null)

  const choose = useMutation({
    mutationFn: ({ part, choice }: { part: 'gap' | 'question' | 'second'; choice: number | null }) => api.choose(worksheet.id, part, choice),
    onSuccess: onChange,
  })
  const more = useMutation({ mutationFn: () => api.moreHelp(worksheet.id), onSuccess: onChange })
  const busy = choose.isPending || more.isPending

  const moves = `${board.at}${board.helps}${board.gap.picked.length}`
  const seen = useRef(moves)
  useEffect(() => {
    if (seen.current !== moves) tray.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    seen.current = moves
  }, [moves])

  const problem = pick(board.problem_text)
  const lines = [problem, ...board.lines, filled(board.gap)]
  const times = startTimes(lines, 150)
  const settled = (times.at(-1) ?? 0) + 500
  const last = latest(board.gap)
  const picture = board.picture && <Picture picture={board.picture} after={last === null ? null : (board.gap.choices[last]?.after ?? null)} />
  const activeGap = board.at === 'second' && board.second ? board.second.gap : board.gap
  const activeLast = latest(activeGap)
  const activeRight = activeLast === null || activeGap.picked.length === 0 ? null : activeGap.choices[activeLast]?.right
  const pen: PenColor = board.at === 'own' || activeRight === true ? 'green' : activeRight === false ? 'red' : 'blue'

  const choices = (part: 'gap' | 'second', gap: BoardGap) => (
    <div role="group" aria-label={t.fillTheBox} className="mt-3 flex flex-wrap items-center gap-2.5">
      {gap.choices.map((choice, i) => (
        <Button
          key={choice.value}
          variant="secondary"
          aria-label={toEditable(`$${choice.value}$`)}
          disabled={busy || gap.picked.includes(i)}
          onClick={() => choose.mutate({ part, choice: i })}
          className="h-12 min-w-16 text-xl"
        >
          <Latex>{choice.value}</Latex>
        </Button>
      ))}
      <NotSure onClick={() => choose.mutate({ part, choice: null })} disabled={busy} />
    </div>
  )

  const header = (
    <header className="flex items-center justify-between gap-3 border-b border-rule px-5 py-2.5">
      <div>
        <h2 className="text-lg">{t.twinTitle}</h2>
        <p className="text-[0.9375rem] text-ink-2">{t.twinBody}</p>
      </div>
      <Button variant="quiet" small onClick={() => setRun(run + 1)} title={t.replay} aria-label={t.replay} className="-mr-2 px-2">
        <RotateCcw aria-hidden className="size-4" />
      </Button>
    </header>
  )

  const footer = (
    <div
      ref={tray}
      key={`tray${run}`}
      aria-live="polite"
      className="animate-rise scroll-mb-6 border-t border-rule bg-sunk px-5 py-4"
      style={{ '--delay': `${moves === 'gap00' ? settled : 0}ms` } as React.CSSProperties}
    >
      {board.at === 'gap' && (
        <>
          <Prompt>{board.gap.picked.length || board.helps ? t.fillAgain : t.fillTheBox}</Prompt>
          {choices('gap', board.gap)}
        </>
      )}
      {board.at === 'question' && board.question && (
        <>
          <Prompt>
            <MathText>{pick(board.question.ask)}</MathText>
          </Prompt>
          <div className="mt-3 flex flex-col items-start gap-2">
            {board.question.options.map((option, i) => (
              <Button
                key={i}
                variant="secondary"
                disabled={busy}
                onClick={() => choose.mutate({ part: 'question', choice: i })}
                className="h-auto min-h-11 py-2 text-left whitespace-normal"
              >
                <span>
                  <MathText>{pick(option)}</MathText>
                </span>
              </Button>
            ))}
            <NotSure onClick={() => choose.mutate({ part: 'question', choice: null })} disabled={busy} />
          </div>
        </>
      )}
      {board.at === 'second' && board.second && (
        <>
          <Prompt>{t.secondPrompt}</Prompt>
          {choices('second', board.second.gap)}
        </>
      )}
      {board.at === 'own' && <Own worksheet={worksheet} />}
      {board.at === 'own' && board.helps < worksheet.hints_total && worksheet.status === 'tutoring' && (
        <Button variant="quiet" small className="mt-3 -ml-3" onClick={() => more.mutate()} busy={more.isPending}>
          {!more.isPending && <LifeBuoy aria-hidden className="size-4" />}
          {t.moreHelp}
        </Button>
      )}
      {board.writing && board.at !== 'own' && board.gap.picked.length > 0 && (
        <p className="mt-3 flex items-center gap-2 text-[0.9375rem] text-ink-2">
          <Spinner className="size-4 text-pen" />
          {t.helpComing}
        </p>
      )}
      <ErrorNote error={choose.error ?? more.error} className="mt-3" />
    </div>
  )

  return (
    <section aria-label={t.twinTitle} className="mt-6">
      <Board pen={pen} header={header} footer={footer}>
        {/* Tapping the board is a shortcut for the impatient. Nothing is hidden from anyone who does not. */}
        <div key={run} ref={paper} onClick={() => finishWriting(paper.current)} className="chalk space-y-2 px-5 pt-4 pb-5 text-xl text-ink">
          <p>
            <Written delay={times[0]}>{problem}</Written>
          </p>
          {board.lines.map((line, i) => (
            <p key={i} className="math-scroll">
              <Written delay={times[i + 1]}>{line}</Written>
            </p>
          ))}
          {board.step && (
            <div>
              <p className="math-scroll text-ink">
                <Written>{board.step.line}</Written>
              </p>
              <p className="animate-rise font-sans text-[0.9375rem] text-ink-2">
                <MathText>{pick(board.step.why)}</MathText>
              </p>
            </div>
          )}
          <GapLine gap={board.gap} delay={times.at(-1) ?? 0} />
          {picture && (
            <div className="animate-rise pt-2 font-sans" style={{ '--delay': `${settled - 250}ms` } as React.CSSProperties}>
              {picture}
            </div>
          )}
          <Says gap={board.gap} />
          {board.rule && (
            <p className="pt-1 font-bold">
              <span className="inline-block rounded-md bg-marker/75 px-2 py-0.5 text-marker-ink">
                <Written delay={300}>{pick(board.rule)}</Written>
              </span>
            </p>
          )}
          {board.second && <Second second={board.second} />}
        </div>
      </Board>
    </section>
  )
}

const Prompt = ({ children }: { children: ReactNode }) => <p className="text-lg font-semibold">{children}</p>

function NotSure({ onClick, disabled }: { onClick: () => void; disabled: boolean }) {
  const { t } = useLanguage()
  return (
    <Button variant="quiet" onClick={onClick} disabled={disabled} className="px-3">
      {t.notSure}
    </Button>
  )
}

function GapLine({ gap, delay }: { gap: BoardGap; delay: number }) {
  const last = latest(gap)
  const right = last === null ? null : gap.choices[last]?.right
  return (
    <p className={`math-scroll py-1 text-2xl ${right === true ? 'text-green' : right === false ? 'text-red' : 'text-blue'}`}>
      <Written delay={delay}>{filled(gap)}</Written>
    </p>
  )
}

/** What the latest choice did. */
function Says({ gap }: { gap: BoardGap }) {
  const { pick } = useLanguage()
  const last = latest(gap)
  const choice = last === null ? undefined : gap.choices[last]
  if (!choice?.says || gap.picked.length === 0) return null
  return (
    <p key={last} className="animate-rise flex items-start gap-2.5 font-sans text-[1.0625rem]" style={{ '--delay': '500ms' } as React.CSSProperties}>
      <PenMark mark={choice.right ? 'right' : 'wrong'} delay={500} />
      <span>
        <MathText>{pick(choice.says)}</MathText>
      </span>
    </p>
  )
}

function Second({ second }: { second: NonNullable<Twin['second']> }) {
  const { pick } = useLanguage()
  const problem = pick(second.problem_text)
  const times = startTimes([problem, ...second.lines, filled(second.gap)], 900)
  return (
    <div className="mt-4 space-y-2 border-t border-dashed border-line pt-4">
      <p>
        <Written delay={times[0]}>{problem}</Written>
      </p>
      {second.lines.map((line, i) => (
        <p key={i} className="math-scroll">
          <Written delay={times[i + 1]}>{line}</Written>
        </p>
      ))}
      <GapLine gap={second.gap} delay={times.at(-1) ?? 0} />
      <Says gap={second.gap} />
    </div>
  )
}

/** Back to the student's own problem, with the line that went wrong in front of them. */
function Own({ worksheet }: { worksheet: Worksheet }) {
  const { t } = useLanguage()
  const { error_step, steps, status, turns } = worksheet
  const line = error_step === null ? null : steps[error_step - 1]
  const fixed = turns.findLast((turn) => turn.meta.verdict)?.meta.verdict === 'step_ok'
  if (status !== 'tutoring' || fixed) return <Prompt>{t.twinOver}</Prompt>
  if (!line || error_step === null) return <Prompt>{t.ownNext}</Prompt>
  return (
    <>
      <Prompt>{t.ownFix(error_step)}</Prompt>
      <p className="math-scroll mt-2 font-hand text-lg text-red">
        <MathText>{line.text}</MathText>
      </p>
    </>
  )
}
