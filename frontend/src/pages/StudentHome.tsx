import { useInfiniteQuery } from '@tanstack/react-query'
import { AlertTriangle, Camera, Check, CheckCircle2, Clock, Eye, ListTodo, Pencil, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { Assigned } from '../components/Assigned'
import { JoinClassDialog } from '../components/ClassDialogs'
import { Avatar, Banner, Count, DueChip, Kpi, Kpis, Panel } from '../components/dashboard'
import { Examples } from '../components/Examples'
import { MathText } from '../components/MathText'
import { Button, buttonClass, LoadFailure, Loading, PerformanceBarChart, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { byDueDate, count, useAssignments } from '../lib/assignments'
import { useLanguage } from '../lib/language'
import { useTitle } from '../lib/session'
import type { Me, StudentAssignment, StudentHome, WorksheetStatus, WorksheetSummary } from '../lib/types'

const RECENT = 5

export function StudentHomePage({ me }: { me: Me }) {
  const { t } = useLanguage()
  useTitle(t.dashboard)
  const inClass = me.classes.length > 0
  const assignments = useAssignments(inClass)
  const home = useInfiniteQuery({
    queryKey: ['home'],
    queryFn: ({ pageParam }) => api.home(pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last.has_more ? pages.reduce((sum, page) => sum + page.worksheets.length, 0) : undefined),
    staleTime: 0,
  })
  const [all, setAll] = useState(false)
  const first = home.data?.pages[0]
  const worksheets = home.data?.pages.flatMap((page) => page.worksheets) ?? []
  const showExamples = me.guest || (first !== undefined && worksheets.length === 0)

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl sm:text-4xl">{t.hello(me.name.split(' ')[0] ?? me.name)}</h1>
        <Link to="/new" className={buttonClass()}>
          <Camera aria-hidden className="size-5" />
          {t.newProblem}
        </Link>
      </div>

      {inClass && assignments.error && !assignments.data && <LoadFailure error={assignments.error} retry={() => void assignments.refetch()} />}
      {inClass && assignments.isPending && (
        <Loading>
          <Skeleton className="h-36" />
          <Skeleton className="mt-8 h-60" />
        </Loading>
      )}
      {assignments.data && <FromTeachers items={assignments.data} classes={me.classes} />}

      {showExamples && <Examples />}

      {home.isPending && (
        <Loading>
          <Skeleton className="h-64" />
        </Loading>
      )}
      {home.error && !first && <LoadFailure error={home.error} retry={() => void home.refetch()} />}
      {first && (
        <div className="grid gap-5 @3xl/main:grid-cols-2">
          <Panel id="performance" title={t.performance}>
            <Performance topics={first.topics} />
          </Panel>
          <Panel id="recent" title={t.recentActivity}>
            {worksheets.length === 0 ? (
              <NoProblems />
            ) : (
              <ul className="-mx-2 divide-y divide-rule">
                {worksheets.slice(0, all ? undefined : RECENT).map((item) => (
                  <Activity key={item.id} item={item} />
                ))}
              </ul>
            )}
            {(home.hasNextPage || (!all && worksheets.length > RECENT)) && (
              <Button
                variant="secondary"
                small
                className="mt-4 self-center"
                busy={home.isFetchingNextPage}
                onClick={() => {
                  if (all) void home.fetchNextPage()
                  setAll(true)
                }}
              >
                {t.loadMore}
              </Button>
            )}
          </Panel>
        </div>
      )}

      <Classes me={me} assignments={assignments.data ?? []} />
      {first && <Patterns patterns={first.patterns} />}
    </div>
  )
}

function FromTeachers({ items, classes }: { items: StudentAssignment[]; classes: Me['classes'] }) {
  const { t } = useLanguage()
  const numbers = count(items)
  const open = items.filter((item) => item.state !== 'done').sort(byDueDate)
  return (
    <>
      <Kpis>
        <Kpi icon={<ListTodo />} value={numbers.all} label={t.assigned} note={t.stillOpen(numbers.open)} tone="muted" />
        <Kpi icon={<Clock />} value={numbers.dueToday} label={t.dueTodayLabel} note={numbers.dueToday ? t.doFirst : t.allClear} tone={numbers.dueToday ? 'red' : 'green'} />
        <Kpi icon={<CheckCircle2 />} value={numbers.doneThisWeek} label={t.doneThisWeek} note={t.keepGoing} tone="green" />
        <Kpi icon={<AlertTriangle />} value={numbers.overdue} label={t.overdueLabel} note={numbers.overdue ? t.catchUp : t.allClear} tone={numbers.overdue ? 'red' : 'green'} />
      </Kpis>
      <section aria-labelledby="assigned">
        <div className="mb-4 flex items-center gap-2.5">
          <h2 id="assigned" className="text-xl">
            {t.toSolve}
          </h2>
          {open.length > 0 && <Count>{open.length}</Count>}
        </div>
        {open.length > 0 ? <Assigned items={open} classes={classes} /> : <p className="card px-5 py-6 text-ink-2">{t.toSolveEmpty}</p>}
      </section>
    </>
  )
}

/** Columns: how many problems were checked in a topic, filled up to how many of them were solved. */
function Performance({ topics }: { topics: StudentHome['topics'] }) {
  const { t, pick } = useLanguage()
  const most = Math.max(1, ...topics.map((topic) => topic.checked))
  const bars = topics.map(({ topic, checked, solved }) => {
    const label = pick(topic)
    return {
      id: topic.en ?? label,
      label,
      trackHeight: Math.max(22, Math.round((checked / most) * 100)),
      fillPercent: checked > 0 ? Math.round((solved / checked) * 100) : 0,
      tooltipPrimary: `${solved}/${checked}`,
      tooltipSecondary: `${checked > 0 ? Math.round((solved / checked) * 100) : 0}%`,
      summary: t.solvedOf(solved, checked),
    }
  })
  return <PerformanceBarChart bars={bars} emptyText={t.performanceEmpty} />
}

function NoProblems() {
  const { t } = useLanguage()
  return (
    <div className="py-4">
      <h3 className="text-lg">{t.noProblemsTitle}</h3>
      <p className="mt-1.5 text-ink-2">{t.noProblemsBody}</p>
      <Link to="/new" className={`${buttonClass('secondary', true)} mt-4`}>
        {t.newProblem}
      </Link>
    </div>
  )
}

const STATUS_ICON: Record<WorksheetStatus, ReactNode> = {
  reading: <Clock />,
  review: <Pencil />,
  checking: <Clock />,
  tutoring: <Pencil />,
  solved: <Check />,
  revealed: <Eye />,
  failed: <X />,
}
const STATUS_STYLE: Partial<Record<WorksheetStatus, string>> = { solved: 'bg-green-wash text-green', failed: 'bg-red-wash text-red', tutoring: 'bg-blue-wash text-blue', review: 'bg-blue-wash text-blue' }

function Activity({ item }: { item: WorksheetSummary }) {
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
      <Link to={`/p/${item.id}`} className="flex items-start gap-3 rounded-xl px-2 py-2.5 transition-colors hover:bg-sunk">
        <span aria-hidden className={`mt-0.5 grid size-8 shrink-0 place-items-center rounded-full [&>svg]:size-4 ${STATUS_STYLE[item.status] ?? 'bg-sunk text-ink-2'}`}>
          {STATUS_ICON[item.status]}
        </span>
        <span className="min-w-0 flex-1">
          <span className="line-clamp-2">
            <span className="font-semibold">{status[item.status]}</span>{' '}
            <span className="text-ink-2">{item.problem_text ? <MathText>{item.problem_text}</MathText> : t.untitledProblem}</span>
          </span>
          <span className="mt-0.5 block text-sm text-ink-3">{details.join(' · ')}</span>
        </span>
      </Link>
    </li>
  )
}

function Classes({ me, assignments }: { me: Me; assignments: StudentAssignment[] }) {
  const { t } = useLanguage()
  const [joining, setJoining] = useState(false)
  return (
    <section aria-labelledby="classes">
      <div className="mb-4 flex items-center gap-2.5">
        <h2 id="classes" className="text-xl">
          {t.yourClasses}
        </h2>
        {me.classes.length > 0 && <Count>{me.classes.length}</Count>}
      </div>
      {me.classes.length === 0 ? (
        <div className="card flex flex-wrap items-center justify-between gap-4 px-5 py-5">
          <p className="text-ink-2">{t.noClassesYet}</p>
          <Button variant="secondary" onClick={() => setJoining(true)}>
            {t.joinClass}
          </Button>
        </div>
      ) : (
        <ul className="grid gap-5 @xl/main:grid-cols-2 @4xl/main:grid-cols-3">
          {me.classes.map((item, i) => {
            const open = assignments.filter((one) => one.class_id === item.id && one.state !== 'done').sort(byDueDate)
            const next = open[0]
            return (
              <li key={item.id}>
                <Link to={`/class/${item.id}`} className="card pressable flex h-full flex-col overflow-hidden hover:border-ink-3">
                  <Banner index={i} className="h-24 px-5 pt-4">
                    <h3 className="truncate pr-14 text-[1.0625rem]">{item.name}</h3>
                    <p className="truncate pr-14 text-sm text-white/85">{t.taughtBy(item.teacher)}</p>
                  </Banner>
                  <Avatar name={item.teacher} className="relative -mt-7 mr-5 size-14 self-end text-base ring-4 ring-sheet" />
                  <div className="-mt-3 flex min-h-20 flex-1 flex-col items-start gap-1.5 px-5 pb-4">
                    {next ? (
                      <>
                        <DueChip day={next.due_on} done={false} />
                        <p className="line-clamp-2 font-medium">{next.title}</p>
                      </>
                    ) : (
                      <p className="text-ink-3">{t.nothingDue}</p>
                    )}
                  </div>
                  <p className="flex items-center justify-between gap-3 border-t border-rule px-5 py-3 text-[0.9375rem]">
                    <span className="text-ink-2">{open.length > 0 && t.openTasks(open.length)}</span>
                    <span className="font-semibold">{t.openClass}</span>
                  </p>
                </Link>
              </li>
            )
          })}
        </ul>
      )}
      <JoinClassDialog open={joining} onClose={() => setJoining(false)} />
    </section>
  )
}

function Patterns({ patterns }: { patterns: StudentHome['patterns'] }) {
  const { t, pick } = useLanguage()
  return (
    <Panel id="patterns" title={t.yourPatterns}>
      {patterns.length === 0 ? (
        <p className="text-ink-2">{t.noPatterns}</p>
      ) : (
        <ul className="grid gap-x-8 gap-y-5 @2xl/main:grid-cols-2">
          {patterns.slice(0, 6).map(({ misconception, count: seen, solved }) => (
            <li key={misconception.slug}>
              <div className="flex items-baseline justify-between gap-3">
                <p className="font-semibold">{pick(misconception.name)}</p>
                <p className="shrink-0 text-sm text-ink-3">{t.patternFixed(solved, seen)}</p>
              </div>
              <div aria-hidden className="mt-2 h-1.5 overflow-hidden rounded-full bg-sunk">
                <div className={`h-full rounded-full transition-[width] duration-300 ${solved / seen < 0.6 ? 'bg-red' : 'bg-apple-blue'}`} style={{ width: `${(solved / seen) * 100}%` }} />
              </div>
              <p className="mt-2 text-[0.9375rem] text-ink-2">{pick(misconception.description)}</p>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}
