import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check } from 'lucide-react'
import { Link, useParams } from 'react-router'
import { MathText } from '../components/MathText'
import { ProblemCard } from '../components/ProblemCard'
import { Button, buttonClass, ErrorNote, LoadFailure, Loading, Skeleton, Spinner } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { useOpenAssignment } from '../lib/assignments'
import { useLanguage } from '../lib/language'
import { useTitle } from '../lib/session'
import type { Worksheet } from '../lib/types'
import { NotFound } from './Problems'
import { Review } from './Review'
import { Workspace } from './Workspace'

/** Whether the server is still writing something for this page. The marks come first, then the words and the board. */
function isWorking(worksheet: Worksheet | undefined) {
  if (!worksheet) return false
  const { status, stage, board } = worksheet
  return status === 'reading' || status === 'checking' || stage === 'explaining' || board?.status === 'preparing' || (board?.kind === 'twin' && board.writing)
}

export function WorksheetPage() {
  const { id = '' } = useParams()
  const { t } = useLanguage()
  const client = useQueryClient()
  const { data, error, refetch } = useQuery({
    queryKey: ['worksheet', id],
    queryFn: () => api.worksheet(id),
    refetchInterval: (query) => (isWorking(query.state.data) ? 1200 : false),
    staleTime: 0,
    // A turn that is being written can arrive while a refetch is under way, so the page only refetches when asked.
    refetchOnWindowFocus: (query) => isWorking(query.state.data),
  })
  useTitle(t.newTitle)
  const update = (worksheet: Worksheet) => {
    // A refetch that set off before this answer must not put the older state back.
    void client.cancelQueries({ queryKey: ['worksheet', worksheet.id] })
    client.setQueryData(['worksheet', worksheet.id], worksheet)
  }

  if (error && !data) {
    if (error instanceof ApiError && error.status === 404) return <NotFound />
    return <LoadFailure error={error} retry={() => void refetch()} />
  }
  if (!data) {
    return (
      <Loading>
        <Skeleton className="h-28 w-full" />
        <Skeleton className="mt-6 h-72 w-full" />
      </Loading>
    )
  }
  switch (data.status) {
    case 'reading':
      return <Reading worksheet={data} />
    case 'review':
      // The key starts a fresh form if the photo is replaced and read again.
      return <Review key={data.work_image} worksheet={data} onChange={update} />
    case 'checking':
      return <Checking worksheet={data} />
    case 'failed':
      return <Failed worksheet={data} onChange={update} />
    default:
      return <Workspace key={data.id} worksheet={data} onChange={update} />
  }
}

function Reading({ worksheet }: { worksheet: Worksheet }) {
  const { t } = useLanguage()
  const image = worksheet.work_image ?? worksheet.problem_image
  return (
    <div className="mx-auto max-w-xl py-6 text-center">
      <div className="relative overflow-hidden card">
        {image && <img src={image} alt="" className="max-h-96 w-full object-contain opacity-70" />}
        <div aria-hidden className="animate-sweep absolute inset-0 border-b-2 border-pen bg-linear-to-t from-pen/20 to-transparent to-35%" />
      </div>
      <div role="status" className="mt-7">
        <h1 className="text-2xl">{t.readingTitle}</h1>
        <p className="mt-2 text-ink-2">{t.readingBody}</p>
      </div>
    </div>
  )
}

const STAGES = ['translating', 'verifying', 'explaining'] as const

function Checking({ worksheet }: { worksheet: Worksheet }) {
  const { t } = useLanguage()
  const current = STAGES.indexOf(worksheet.stage ?? 'translating')
  const labels = [t.stageTranslating, t.stageVerifying, t.stageExplaining]
  return (
    <div className="grid gap-8 @3xl/main:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <div>
        <ProblemCard worksheet={worksheet} />
        <ol className="ruled relative mt-5 overflow-hidden card">
          {worksheet.steps.map((step, i) => (
            <li key={i} className="grid min-h-14 grid-cols-[3.25rem_minmax(0,1fr)] items-center border-b border-rule last:border-b-0">
              <span aria-hidden className="text-center text-[0.9375rem] text-ink-3 tabular-nums">
                {i + 1}
              </span>
              <span className="math-scroll px-4 py-3 font-hand text-lg">
                <MathText>{step.text}</MathText>
              </span>
            </li>
          ))}
          <span aria-hidden className="animate-sweep pointer-events-none absolute inset-0 border-b-2 border-pen bg-linear-to-t from-pen/12 to-transparent to-40%" />
        </ol>
      </div>
      <div role="status" className="@3xl/main:pt-6">
        <ol className="space-y-5">
          {labels.map((label, i) => (
            <li key={label} className={`flex items-center gap-3.5 text-xl ${i === current ? 'font-semibold' : 'text-ink-3'}`}>
              <span className="grid size-7 shrink-0 place-items-center">
                {i < current && <Check aria-hidden className="size-6 text-green" strokeWidth={2.5} />}
                {i === current && <Spinner className="size-6 text-pen" />}
                {i > current && <span aria-hidden className="size-2 rounded-full bg-line" />}
              </span>
              {label}
            </li>
          ))}
        </ol>
        <p className="mt-7 max-w-sm text-ink-2">{t.checkingNote}</p>
      </div>
    </div>
  )
}

/** Errors that the same photo would only run into again. */
const NEEDS_NEW_INPUT = new Set(['unreadable_photo', 'not_a_problem', 'no_problem_found', 'refused'])

function Failed({ worksheet, onChange }: { worksheet: Worksheet; onChange: (worksheet: Worksheet) => void }) {
  const { t } = useLanguage()
  const retry = useMutation({ mutationFn: () => api.retry(worksheet.id), onSuccess: onChange })
  const startAgain = useOpenAssignment()
  const needsNew = NEEDS_NEW_INPUT.has(worksheet.error_code ?? '')
  const image = worksheet.work_image ?? worksheet.problem_image
  const assignment = worksheet.assignment
  return (
    <div className="mx-auto max-w-xl py-6">
      {worksheet.problem_text ? (
        <ProblemCard worksheet={worksheet} />
      ) : (
        image && <img src={image} alt={t.problemPhotoAlt} className="max-h-72 w-full rounded-xl border border-line bg-sheet object-contain" />
      )}
      <ErrorNote error={retry.error ?? startAgain.error ?? worksheet.error_code ?? 'internal'} className="mt-5" />
      <div className="mt-5 flex flex-wrap gap-3">
        {assignment && needsNew ? (
          <Button onClick={() => startAgain.mutate(assignment.id)} busy={startAgain.isPending}>
            {t.startAgain}
          </Button>
        ) : (
          !needsNew && (
            <Button onClick={() => retry.mutate()} busy={retry.isPending}>
              {t.tryAgain}
            </Button>
          )
        )}
        {assignment ? (
          <Link to="/" className={buttonClass('secondary')}>
            {t.backToDashboard}
          </Link>
        ) : (
          <Link to="/new" className={buttonClass(needsNew ? 'primary' : 'secondary')}>
            {t.anotherProblem}
          </Link>
        )}
      </div>
    </div>
  )
}
