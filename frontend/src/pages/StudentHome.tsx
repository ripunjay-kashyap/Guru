import { useInfiniteQuery, useMutation } from '@tanstack/react-query'
import { Camera } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'
import { Link } from 'react-router'
import { Examples } from '../components/Examples'
import { MathText } from '../components/MathText'
import { Button, buttonClass, Confirm, ErrorNote, Field, LoadFailure, Loading, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useEnter, useTitle } from '../lib/session'
import type { Me, StudentHome, WorksheetStatus, WorksheetSummary } from '../lib/types'

export function StudentHomePage({ me }: { me: Me }) {
  const { t } = useLanguage()
  useTitle(t.yourProblems)
  const home = useInfiniteQuery({
    queryKey: ['home'],
    queryFn: ({ pageParam }) => api.home(pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last.has_more ? pages.reduce((sum, page) => sum + page.worksheets.length, 0) : undefined),
    staleTime: 0,
  })
  const first = home.data?.pages[0]
  const worksheets = home.data?.pages.flatMap((page) => page.worksheets) ?? []

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl sm:text-4xl">{t.hello(me.name.split(' ')[0] ?? me.name)}</h1>
        <Link to="/new" className={buttonClass()}>
          <Camera aria-hidden className="size-5" />
          {t.newProblem}
        </Link>
      </div>
      <div className="mt-8 grid gap-10 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-10">
          {me.guest && <Examples />}
          <section aria-labelledby="problems">
            <div className="mb-3 flex items-baseline justify-between gap-4">
              <h2 id="problems" className="text-xl">
                {t.yourProblems}
              </h2>
              {first && first.checked > 0 && <p className="text-ink-2">{t.problemsSolved(first.solved, first.checked)}</p>}
            </div>
            {home.isPending && <ListSkeleton />}
            {home.error && !first && <LoadFailure error={home.error} retry={() => void home.refetch()} />}
            {first && worksheets.length === 0 && <NoProblems />}
            {worksheets.length > 0 && (
              <ul className="divide-y divide-rule overflow-hidden rounded-xl bg-sheet shadow-lift">
                {worksheets.map((item) => (
                  <ProblemRow key={item.id} item={item} />
                ))}
              </ul>
            )}
            {home.hasNextPage && (
              <Button variant="secondary" className="mt-4" busy={home.isFetchingNextPage} onClick={() => void home.fetchNextPage()}>
                {t.loadMore}
              </Button>
            )}
          </section>
          {!me.guest && first && worksheets.length === 0 && <Examples />}
        </div>
        <aside className="space-y-10">
          {first && <Patterns patterns={first.patterns} />}
          <Classes me={me} />
        </aside>
      </div>
    </>
  )
}

function ListSkeleton() {
  return (
    <Loading>
      <div className="divide-y divide-rule rounded-xl bg-sheet shadow-lift">
        {[0, 1, 2].map((i) => (
          <div key={i} className="px-5 py-4">
            <Skeleton className="h-5 w-3/4" />
            <Skeleton className="mt-2.5 h-4 w-1/3" />
          </div>
        ))}
      </div>
    </Loading>
  )
}

function NoProblems() {
  const { t } = useLanguage()
  return (
    <div className="ruled rounded-xl bg-sheet py-12 pr-6 pl-[4.75rem] shadow-lift">
      <h3 className="text-xl">{t.noProblemsTitle}</h3>
      <p className="mt-2 max-w-md text-ink-2">{t.noProblemsBody}</p>
      <Link to="/new" className={`${buttonClass('secondary')} mt-5`}>
        {t.newProblem}
      </Link>
    </div>
  )
}

const STATUS_STYLE: Partial<Record<WorksheetStatus, string>> = {
  solved: 'text-green',
  failed: 'text-red',
  review: 'text-pen',
}

function ProblemRow({ item }: { item: WorksheetSummary }) {
  const { t, pick, date } = useLanguage()
  const status: Record<WorksheetStatus, string> = {
    reading: t.statusReading,
    review: t.statusReview,
    checking: t.statusChecking,
    tutoring: t.statusTutoring,
    solved: t.statusSolved,
    revealed: t.statusRevealed,
    failed: t.statusFailed,
  }
  const details = [item.example ? t.example : null, item.is_practice ? t.practice : null, pick(item.topic), pick(item.misconception), date(item.created_at)].filter(Boolean)
  return (
    <li>
      <Link to={`/p/${item.id}`} className="block px-5 py-4 transition-colors hover:bg-sunk focus-visible:-outline-offset-2">
        <div className="flex items-baseline justify-between gap-4">
          <p className="line-clamp-2 min-w-0 font-medium">
            {item.problem_text ? <MathText>{item.problem_text}</MathText> : t.untitledProblem}
          </p>
          <span className={`shrink-0 text-[0.9375rem] font-medium ${STATUS_STYLE[item.status] ?? 'text-ink-2'}`}>{status[item.status]}</span>
        </div>
        <p className="mt-1 text-[0.9375rem] text-ink-3">{details.join(' · ')}</p>
      </Link>
    </li>
  )
}

function Patterns({ patterns }: { patterns: StudentHome['patterns'] }) {
  const { t, pick } = useLanguage()
  return (
    <section aria-labelledby="patterns">
      <h2 id="patterns" className="text-xl">
        {t.yourPatterns}
      </h2>
      {patterns.length === 0 ? (
        <p className="mt-2 text-ink-2">{t.noPatterns}</p>
      ) : (
        <ul className="mt-3 space-y-4">
          {patterns.slice(0, 5).map(({ misconception, count, solved }) => (
            <li key={misconception.slug}>
              <p className="font-semibold">{pick(misconception.name)}</p>
              <p className="text-[0.9375rem] text-ink-2">{pick(misconception.description)}</p>
              <p className="mt-0.5 text-[0.9375rem] text-ink-3">
                {t.timesSeen(count)}, {t.patternFixed(solved, count)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Classes({ me }: { me: Me }) {
  const { t } = useLanguage()
  const enter = useEnter()
  const [code, setCode] = useState('')
  const [leaving, setLeaving] = useState<Me['classes'][number] | null>(null)
  const join = useMutation({
    mutationFn: api.joinClass,
    onSuccess: (next) => {
      enter(next)
      setCode('')
    },
  })
  const leave = useMutation({
    mutationFn: api.leaveClass,
    onSuccess: (next) => {
      enter(next)
      setLeaving(null)
    },
  })
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (code.trim()) join.mutate(code)
  }
  return (
    <section aria-labelledby="classes">
      <h2 id="classes" className="text-xl">
        {me.classes.length ? t.yourClasses : t.joinClass}
      </h2>
      {me.classes.length > 0 && (
        <ul className="mt-3 space-y-2">
          {me.classes.map((item) => (
            <li key={item.id} className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="truncate font-semibold">{item.name}</p>
                <p className="truncate text-[0.9375rem] text-ink-3">{t.taughtBy(item.teacher)}</p>
              </div>
              <Button variant="quiet" small onClick={() => setLeaving(item)}>
                {t.leave}
              </Button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={submit} className="mt-4">
        <div className="flex items-end gap-2">
          <Field
            label={t.classCode}
            value={code}
            onChange={(event) => setCode(event.target.value.toUpperCase())}
            maxLength={12}
            autoComplete="off"
            spellCheck={false}
            className="flex-1"
          />
          <Button type="submit" variant="secondary" busy={join.isPending} disabled={!code.trim()}>
            {t.join}
          </Button>
        </div>
        <ErrorNote error={join.error} className="mt-3" />
        <p className="mt-2 text-[0.9375rem] text-ink-3">{t.joinPrivacy}</p>
      </form>
      <Confirm
        open={leaving !== null}
        onClose={() => setLeaving(null)}
        title={t.leaveTitle(leaving?.name ?? '')}
        body={t.leaveBody}
        action={t.leave}
        busy={leave.isPending}
        error={leave.error}
        onConfirm={() => leaving && leave.mutate(leaving.id)}
      />
    </section>
  )
}
