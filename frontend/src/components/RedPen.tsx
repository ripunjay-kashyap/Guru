import { useMutation } from '@tanstack/react-query'
import { ArrowRight, CircleCheck } from 'lucide-react'
import { useId, useRef, useState, type ReactNode, type SyntheticEvent } from 'react'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import type { RedPenBoard, Worksheet } from '../lib/types'
import { Board } from './Board'
import { Circled, finishWriting, startTimes, Written } from './Handwriting'
import { MathText } from './MathText'
import { PenMark } from './Sheet'
import { SpeakButton } from './SpeakButton'
import { Button, ErrorNote, Spinner } from './ui'

interface Props {
  worksheet: Worksheet
  board: RedPenBoard
  onChange: (worksheet: Worksheet) => void
}

/** The student's own solution, written out again with one line quietly broken. Finding it needs no AI, so it is instant. */
export function RedPenSheet({ worksheet, board, onChange }: Props) {
  const { t } = useLanguage()
  const id = useId()
  const sheet = useRef<HTMLOListElement>(null)
  const pickLine = useMutation({ mutationFn: (line: number) => api.pickLine(worksheet.id, line), onSuccess: onChange })
  const times = startTimes(board.lines, 200)
  const open = board.at === 'find'
  return (
    <div>
      <Board pen={open ? 'red' : board.at === 'done' ? 'green' : 'red'}>
        <ol
          ref={sheet}
          aria-label={t.redPenSheet}
          // The first press anywhere finishes the writing, so a quick reader is never kept waiting.
          onPointerDown={() => finishWriting(sheet.current)}
          className="chalk"
        >
          {board.lines.map((text, i) => {
            const number = i + 1
            const found = board.found === number
            const ticked = board.ticked.includes(number)
            return (
              <li key={`${number}${text}`} className="relative grid min-h-16 grid-cols-[3.25rem_minmax(0,1fr)_auto] items-center border-b border-rule last:border-b-0">
                {/* Laid over the line, so that the writing stays put when the line can no longer be pressed. */}
                {open && !ticked && (
                  <button
                    type="button"
                    aria-labelledby={`${id}${number}`}
                    disabled={pickLine.isPending}
                    onClick={() => pickLine.mutate(number)}
                    className="cursor-red-pen absolute inset-0 transition-colors duration-150 hover:bg-red/8 focus-visible:-outline-offset-2 active:bg-red/15"
                  />
                )}
                <span aria-hidden className="text-center font-sans text-[0.9375rem] text-ink-3 tabular-nums">
                  {number}
                </span>
                <span id={`${id}${number}`} className="math-scroll px-4 py-3.5 text-xl text-blue">
                  <span className="sr-only">{t.lineN(number)}: </span>
                  <span className="inline-block px-3.5 py-0.5">
                    <Circled on={found}>
                      <Written delay={times[i]}>{text}</Written>
                    </Circled>
                  </span>
                  {found && board.original && (
                    <span className="mt-2 block px-3.5 font-bold text-red">
                      <Written delay={350}>{board.original}</Written>
                    </span>
                  )}
                </span>
                <span className="px-4">
                  {ticked && (
                    <>
                      <PenMark mark="right" />
                      <span className="sr-only">{t.stillTrue}</span>
                    </>
                  )}
                </span>
              </li>
            )
          })}
        </ol>
      </Board>
      <ErrorNote error={pickLine.error} className="mt-3" />
    </div>
  )
}

interface PanelProps {
  worksheet: Worksheet
  /** Null while the board is still being prepared. */
  board: RedPenBoard | null
  started: boolean
  onStart: () => void
  onSkip: () => void
  onChange: (worksheet: Worksheet) => void
}

/** What the student is asked to do: find the line, then say what is wrong with it. */
export function RedPenPanel({ worksheet, board, started, onStart, onSkip, onChange }: PanelProps) {
  const { t, pick } = useLanguage()
  const another = useMutation({
    mutationFn: () => api.anotherLine(worksheet.id),
    onSuccess: (next) => {
      onStart()
      onChange(next)
    },
  })

  if (!board || !started) {
    return (
      <Frame title={t.redPenTitle}>
        <p className="mt-1.5 text-ink-2">{t.redPenIntro}</p>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {/* Not `disabled` while it prepares: it says what it is doing, and becomes ready in place. */}
          <Button onClick={() => board && onStart()} aria-disabled={!board} className={board ? '' : 'opacity-70'}>
            {!board && <Spinner />}
            {board ? t.redPenStart : t.redPenPreparing}
          </Button>
          <Button variant="quiet" onClick={onSkip}>
            {t.notNow}
          </Button>
        </div>
      </Frame>
    )
  }
  const lastTick = board.ticked.at(-1)
  return (
    <Frame title={board.at === 'find' ? t.redPenFind : board.at === 'explain' ? t.redPenFound(board.found ?? 0) : board.at === 'done' ? t.redPenDone : t.redPenShown}>
      {board.at === 'find' && (
        <>
          <p className="mt-1.5 text-ink-2">{t.redPenFindBody}</p>
          {lastTick !== undefined && (
            <p key={lastTick} className="animate-rise mt-3 font-medium">
              {t.redPenStillTrue(lastTick)}
            </p>
          )}
        </>
      )}
      {board.at === 'explain' && board.tries.length === 0 && <p className="mt-1.5 text-ink-2">{t.redPenExplainBody}</p>}
      {board.tries.length > 0 && (
        <ol className="mt-4 space-y-3">
          {board.tries.map((attempt, i) => (
            <li key={i} className="space-y-2">
              <p className="ml-auto w-fit max-w-[85%] rounded-xl rounded-br-sm bg-pen-wash px-4 py-2.5 whitespace-pre-line">
                <span className="sr-only">{t.you}: </span>
                <MathText>{attempt.text}</MathText>
              </p>
              <p className="animate-rise flex items-start gap-2">
                {attempt.understood && <CircleCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-green" />}
                <span>
                  <MathText>{attempt.reply}</MathText>
                </span>
              </p>
            </li>
          ))}
        </ol>
      )}
      {board.at === 'explain' && <Reason worksheet={worksheet} left={board.tries_left} onChange={onChange} />}
      {board.why && (
        <p className="animate-rise mt-4 rounded-lg bg-sunk px-4 py-3">
          <MathText>{pick(board.why)}</MathText>
        </p>
      )}
      {board.another && (
        <Button className="mt-4" onClick={() => another.mutate()} busy={another.isPending}>
          {t.redPenAnother}
          <ArrowRight aria-hidden className="size-4" />
        </Button>
      )}
      <ErrorNote error={another.error} className="mt-3" />
      {(board.at === 'find' || board.at === 'explain') && (
        <Button variant="quiet" small className="mt-3 -ml-3" onClick={onSkip}>
          {t.notNow}
        </Button>
      )}
    </Frame>
  )
}

function Frame({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-live="polite" className="mt-6 card p-5">
      <h2 className="text-xl">{title}</h2>
      {children}
    </section>
  )
}

function Reason({ worksheet, left, onChange }: { worksheet: Worksheet; left: number; onChange: (worksheet: Worksheet) => void }) {
  const { t, language } = useLanguage()
  const [text, setText] = useState('')
  const box = useRef<HTMLTextAreaElement>(null)
  const send = useMutation({
    mutationFn: () => api.giveReason(worksheet.id, text.trim(), language),
    onSuccess: (next) => {
      onChange(next)
      setText('')
    },
  })
  const ready = text.trim() !== '' && !send.isPending
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (ready) send.mutate()
  }
  return (
    <form onSubmit={submit} className="mt-4">
      <textarea
        ref={box}
        autoFocus
        aria-label={t.reasonLabel}
        placeholder={t.reasonPlaceholder}
        value={text}
        readOnly={send.isPending}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event)
        }}
        maxLength={1000}
        rows={2}
        className="field-sizing-content block max-h-48 min-h-20 w-full resize-none rounded-2xl border border-line bg-sheet px-3.5 py-2.5 text-lg outline-none placeholder:text-ink-3 focus:border-pen"
      />
      <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
        <SpeakButton
          disabled={send.isPending}
          onText={(said) => {
            setText((before) => (before.trim() ? `${before.trimEnd()} ${said}` : said))
            box.current?.focus()
          }}
        />
        <div className="ml-auto flex items-center gap-3">
          <span className="text-[0.9375rem] text-ink-3">{t.triesLeft(left)}</span>
          <Button type="submit" small disabled={!ready} busy={send.isPending}>
            {t.sendReason}
          </Button>
        </div>
      </div>
      <ErrorNote error={send.error} className="mt-3" />
    </form>
  )
}
