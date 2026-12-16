import { useInfiniteQuery, useMutation } from '@tanstack/react-query'
import { AlertTriangle, BookOpen, CheckCircle2, Clock, ListTodo, Search, Sparkles, X } from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { MathText } from '../components/MathText'
import { Button, Confirm, LoadFailure, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { BANNER_THEMES, initials, SAMPLE_CLASSROOMS } from '../lib/classrooms'
import { useLanguage } from '../lib/language'
import { useEnter, useTitle } from '../lib/session'
import type { Bilingual, Me, WorksheetStatus } from '../lib/types'

const WEEK_MS = 7 * 24 * 60 * 60 * 1000

interface ChartBucket {
  label: string
  total: number
  solved: number
}

interface ActivityItem {
  id: string
  to: string
  badge: string
  action: string
  title: string
  meta: string
}

const SAMPLE_BUCKETS: { label: Bilingual; total: number; solved: number }[] = [
  { label: { en: 'Quadratics', hi: 'द्विघात' }, total: 5, solved: 4 },
  { label: { en: 'Kinematics', hi: 'गतिकी' }, total: 4, solved: 3 },
  { label: { en: 'Matrices', hi: 'आव्यूह' }, total: 6, solved: 5 },
  { label: { en: 'Laws of Motion', hi: 'गति के नियम' }, total: 3, solved: 2 },
  { label: { en: 'Trig', hi: 'त्रिकोणमिति' }, total: 5, solved: 4 },
]

const SAMPLE_ACTIVITIES: { id: string; badge: string; action: Bilingual; title: Bilingual; meta: Bilingual }[] = [
  {
    id: 'sample-1',
    badge: 'S',
    action: { en: 'Solved', hi: 'हल किया' },
    title: { en: 'Find roots of $x^2 - 5x + 6 = 0$', hi: '$x^2 - 5x + 6 = 0$ के मूल निकालें' },
    meta: { en: 'Quadratics · Today, 11:20 AM', hi: 'द्विघात · आज, 11:20 AM' },
  },
  {
    id: 'sample-2',
    badge: 'S',
    action: { en: 'In progress', hi: 'प्रगति पर' },
    title: { en: 'Car stops from 72 km/h in 50 m', hi: '72 km/h से चलती कार 50 m में रुकती है' },
    meta: { en: 'Kinematics · Today, 9:45 AM', hi: 'गतिकी · आज, 9:45 AM' },
  },
  {
    id: 'sample-3',
    badge: 'M',
    action: { en: 'Joined', hi: 'जुड़े' },
    title: { en: 'Class 10-B: Mathematics', hi: 'कक्षा 10-B: गणित' },
    meta: { en: 'Taught by Meera Iyer · Yesterday', hi: 'शिक्षक: मीरा अय्यर · कल' },
  },
  {
    id: 'sample-4',
    badge: 'S',
    action: { en: 'Solved', hi: 'हल किया' },
    title: { en: 'Evaluate $\\sin^2 30^\\circ + \\cos^2 30^\\circ$', hi: '$\\sin^2 30^\\circ + \\cos^2 30^\\circ$ का मान निकालें' },
    meta: { en: 'Trig · 2 days ago', hi: 'त्रिकोणमिति · 2 दिन पहले' },
  },
]

export function StudentHomePage({ me }: { me: Me }) {
  const { t, pick, date, language } = useLanguage()
  useTitle(t.overview)
  const [leaving, setLeaving] = useState<Me['classes'][number] | null>(null)
  const [sampleMode, setSampleMode] = useState(false)
  const [classQuery, setClassQuery] = useState('')
  const [now] = useState(() => Date.now())
  const enter = useEnter()

  const home = useInfiniteQuery({
    queryKey: ['home'],
    queryFn: ({ pageParam }) => api.home(pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last.has_more ? pages.reduce((sum, page) => sum + page.worksheets.length, 0) : undefined),
    staleTime: 0,
  })

  const leave = useMutation({
    mutationFn: api.leaveClass,
    onSuccess: (next) => {
      enter(next)
      setLeaving(null)
    },
  })

  const first = home.data?.pages[0]
  const worksheets = useMemo(() => home.data?.pages.flatMap((page) => page.worksheets) ?? [], [home.data])
  const checked = first?.checked ?? 0
  const solved = first?.solved ?? 0

  const metrics = useMemo(() => {
    if (sampleMode) {
      return {
        assigned: 4,
        assignedNote: t.completedCount(2),
        dueToday: 1,
        dueTodayNote: t.dueTodayActive,
        dueTone: 'muted' as const,
        completedThisWeek: 5,
        completedNote: '80%',
        overdue: 0,
      }
    }
    const weekAgo = now - WEEK_MS
    let dueToday = 0
    let completedThisWeek = 0
    let overdue = 0
    for (const item of worksheets) {
      if (item.status === 'reading' || item.status === 'review' || item.status === 'checking' || item.status === 'tutoring') {
        dueToday += 1
      } else if (item.status === 'solved') {
        if (new Date(item.created_at).getTime() >= weekAgo) completedThisWeek += 1
      } else if (item.status === 'failed') {
        overdue += 1
      }
    }
    const solvePct = checked > 0 ? Math.round((solved / checked) * 100) : null
    return {
      assigned: checked,
      assignedNote: t.completedCount(solved),
      dueToday,
      dueTodayNote: dueToday === 0 ? t.allClear : t.dueTodayActive,
      dueTone: dueToday === 0 ? ('green' as const) : ('muted' as const),
      completedThisWeek,
      completedNote: solvePct !== null ? `${solvePct}%` : t.allClear,
      overdue,
    }
  }, [sampleMode, worksheets, checked, solved, now, t])

  const locale = language === 'hi' ? 'hi-IN-u-nu-latn' : 'en-IN'
  const chartBuckets = useMemo<ChartBucket[]>(() => {
    if (sampleMode) {
      return SAMPLE_BUCKETS.map((item) => ({
        label: pick(item.label),
        total: item.total,
        solved: item.solved,
      }))
    }
    const byDay = new Map<string, ChartBucket>()
    for (const item of worksheets) {
      const dayKey = item.created_at.slice(0, 10)
      const existing = byDay.get(dayKey) ?? {
        label: new Date(item.created_at).toLocaleDateString(locale, { weekday: 'short', day: 'numeric' }),
        total: 0,
        solved: 0,
      }
      existing.total += 1
      if (item.status === 'solved') existing.solved += 1
      byDay.set(dayKey, existing)
    }
    return [...byDay.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(-5)
      .map(([, value]) => value)
  }, [sampleMode, worksheets, locale, pick])

  const activity = useMemo<ActivityItem[]>(() => {
    if (sampleMode) {
      return SAMPLE_ACTIVITIES.map((item) => ({
        id: item.id,
        to: '/new',
        badge: item.badge,
        action: pick(item.action),
        title: pick(item.title),
        meta: pick(item.meta),
      }))
    }
    const statusLabel: Record<WorksheetStatus, string> = {
      reading: t.activityChecked,
      review: t.activityReview,
      checking: t.activityChecked,
      tutoring: t.activityChecked,
      solved: t.activitySolved,
      revealed: t.statusRevealed,
      failed: t.activityFailed,
    }
    return worksheets.slice(0, 8).map((item) => ({
      id: item.id,
      to: `/p/${item.id}`,
      badge: (me.name.trim()[0] ?? 'S').toUpperCase(),
      action: statusLabel[item.status],
      title: item.problem_text || t.untitledProblem,
      meta: [pick(item.topic), date(item.created_at)].filter(Boolean).join(' · '),
    }))
  }, [sampleMode, worksheets, me.name, t, pick, date])

  const displayedClasses = useMemo(() => {
    const base = sampleMode
      ? SAMPLE_CLASSROOMS.map((item) => {
          const lead = item.assignments[0]
          return {
            id: item.id,
            name: pick(item.name),
            teacher: item.teacher,
            code: item.code,
            banner: item.banner,
            taskKind: lead ? lead.kind : ('clear' as const),
            taskTitle: lead ? pick(lead.title) : null,
            taskDue: lead ? pick(lead.due) : null,
            isSample: true,
          }
        })
      : me.classes.map((item, idx) => ({
          id: item.id,
          name: item.name,
          teacher: item.teacher,
          code: null as string | null,
          banner: BANNER_THEMES[idx % BANNER_THEMES.length] ?? '',
          taskKind: 'clear' as const,
          taskTitle: null as string | null,
          taskDue: null as string | null,
          isSample: false,
        }))
    const query = classQuery.trim().toLowerCase()
    if (!query) return base
    return base.filter(
      (item) =>
        item.name.toLowerCase().includes(query) ||
        item.teacher.toLowerCase().includes(query) ||
        (item.taskTitle?.toLowerCase().includes(query) ?? false),
    )
  }, [sampleMode, me.classes, pick, classQuery])

  return (
    <div className="space-y-6">
      {/* Greeting row + Sample Data pill switch */}
      <div className="flex flex-wrap items-center justify-between gap-4 pt-1 pb-2">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{t.hello(me.name.split(' ')[0] ?? me.name)}</h1>
        <button
          type="button"
          role="switch"
          aria-checked={sampleMode}
          onClick={() => setSampleMode((on) => !on)}
          className="pressable inline-flex items-center gap-2.5 rounded-full border border-line bg-sheet px-3.5 py-1.5 text-[0.875rem] font-medium text-ink shadow-[0_1px_2px_rgba(29,29,31,0.04)] transition-colors hover:border-ink-3"
        >
          <span>{t.sampleData}</span>
          <span
            aria-hidden
            className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors ${
              sampleMode ? 'bg-fg' : 'bg-sunk ring-1 ring-line'
            }`}
          >
            <span
              className={`size-3.5 rounded-full transition-transform ${
                sampleMode ? 'translate-x-[1.125rem] bg-on-fg' : 'translate-x-[0.2rem] bg-ink-3'
              }`}
            />
          </span>
        </button>
      </div>

      {/* Top 4 KPI Cards */}
      <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard icon={<ListTodo aria-hidden className="size-4" />} value={metrics.assigned} label={t.taskAssigned} status={metrics.assignedNote} tone="muted" />
        <KpiCard icon={<Clock aria-hidden className="size-4" />} value={metrics.dueToday} label={t.dueToday} status={metrics.dueTodayNote} tone={metrics.dueTone} />
        <KpiCard icon={<CheckCircle2 aria-hidden className="size-4" />} value={metrics.completedThisWeek} label={t.completedThisWeek} status={metrics.completedNote} tone="green" />
        <KpiCard
          icon={<AlertTriangle aria-hidden className="size-4" />}
          value={metrics.overdue}
          label={t.overdue}
          status={metrics.overdue > 0 ? t.actionRequired : t.allClear}
          tone={metrics.overdue > 0 ? 'red' : 'green'}
        />
      </dl>

      {/* 2-Column Row: Performance & Recent Activity */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <PerformanceCard
          buckets={chartBuckets}
          loading={!sampleMode && home.isPending}
          error={!sampleMode && home.error && !first ? home.error : null}
          retry={() => void home.refetch()}
        />

        <section
          aria-labelledby="recent-activity"
          className="flex min-h-[290px] flex-col rounded-[var(--radius-2xs)] border border-line bg-sheet p-5 shadow-[var(--shadow-xs)]"
        >
          <h2 id="recent-activity" className="text-[1.0625rem] font-semibold">
            {t.recentActivity}
          </h2>
          {activity.length === 0 && (sampleMode || me.classes.length === 0) ? (
            <div className="grid flex-1 place-items-center py-10 text-center">
              <div className="max-w-xs space-y-2">
                <Sparkles aria-hidden className="mx-auto size-5 text-ink-3" />
                <p className="text-[0.9375rem] text-ink-3">{t.noRecentActivity}</p>
              </div>
            </div>
          ) : (
            <>
              <ul className="mt-4 divide-y divide-rule">
                {activity.map((entry) => (
                  <li key={entry.id}>
                    <Link to={entry.to} className="flex items-start gap-3 rounded-xl px-1.5 py-2.5 transition-colors hover:bg-sunk/60">
                      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-sunk text-xs font-semibold text-ink-2 ring-1 ring-line">
                        {entry.badge}
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="text-[0.875rem] leading-snug text-ink">
                          <span className="font-semibold">{entry.action}</span>{' '}
                          <span className="text-ink-2">
                            <MathText>{entry.title}</MathText>
                          </span>
                        </p>
                        <p className="mt-0.5 text-xs text-ink-3">{entry.meta}</p>
                      </div>
                    </Link>
                  </li>
                ))}
                {!sampleMode &&
                  me.classes.slice(0, 3).map((cls) => (
                    <li key={`cls-${cls.id}`} className="flex items-start gap-3 px-1.5 py-2.5">
                      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-sunk text-xs font-semibold text-ink-2 ring-1 ring-line">
                        <BookOpen aria-hidden className="size-3.5" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="text-[0.875rem] font-semibold text-ink">{t.activityJoined(cls.name)}</p>
                        <p className="mt-0.5 text-xs text-ink-3">{t.taughtBy(cls.teacher)}</p>
                      </div>
                    </li>
                  ))}
              </ul>
              {!sampleMode && home.hasNextPage && (
                <div className="mt-4 flex justify-center">
                  <Button variant="secondary" small busy={home.isFetchingNextPage} onClick={() => void home.fetchNextPage()}>
                    {t.loadMore}
                  </Button>
                </div>
              )}
            </>
          )}
        </section>
      </div>

      {/* Standalone "Your classes" heading + search bar directly on page background, followed by Google Classroom-style cards */}
      <section aria-labelledby="classes" className="space-y-4 pt-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <h2 id="classes" className="text-xl font-semibold tracking-tight text-ink">
              {t.yourClasses}
            </h2>
            {displayedClasses.length > 0 && (
              <span className="rounded-full border border-line bg-sheet px-2.5 py-0.5 text-xs font-medium text-ink-2 tabular-nums">
                {displayedClasses.length}
              </span>
            )}
          </div>

          <div className="relative w-full sm:w-64">
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-ink-3" />
            <input
              type="search"
              value={classQuery}
              onChange={(event) => setClassQuery(event.target.value)}
              placeholder={t.searchClasses}
              aria-label={t.searchClasses}
              className="h-9 w-full rounded-full border border-line bg-sheet pr-8 pl-9 text-[0.875rem] text-ink placeholder:text-ink-3 shadow-[0_1px_2px_rgba(29,29,31,0.04)] transition-colors hover:border-ink-3"
            />
            {classQuery && (
              <button
                type="button"
                onClick={() => setClassQuery('')}
                aria-label={t.clearSearch}
                className="pressable absolute top-1/2 right-1.5 grid size-6 -translate-y-1/2 place-items-center rounded-full text-ink-3 hover:bg-sunk hover:text-ink"
              >
                <X aria-hidden className="size-3.5" />
              </button>
            )}
          </div>
        </div>

        {displayedClasses.length === 0 ? (
          <div className="flex min-h-[140px] items-center justify-center gap-3 rounded-[var(--radius-2xs)] border border-line bg-sheet px-5 py-6 text-ink-3 shadow-[var(--shadow-xs)]">
            <BookOpen aria-hidden className="size-5 shrink-0" />
            <p className="text-[0.9375rem]">{classQuery.trim() ? t.noMatchingClasses : t.noClassesJoined}</p>
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-5 md:grid-cols-3">
            {displayedClasses.map((item) => {
              const taskBadge =
                item.taskKind === 'due'
                  ? { label: t.dueLabel, style: 'bg-red-wash text-red' }
                  : item.taskKind === 'assigned'
                    ? { label: t.assignedLabel, style: 'bg-pen-wash text-ink' }
                    : null

              return (
                <li
                  key={item.id}
                  className="flex min-h-[268px] flex-col overflow-hidden rounded-[var(--radius-2xs)] border border-line bg-sheet shadow-[var(--shadow-xs)] transition-colors hover:border-ink-3"
                >
                  <Link to={`/classroom/${item.id}`} className="group flex flex-1 flex-col">
                    {/* Google Classroom-style Banner */}
                    <div className={`relative flex h-24 flex-col justify-start overflow-hidden px-5 pt-4 pb-3 text-white ${item.banner}`}>
                      <div aria-hidden className="pointer-events-none absolute -top-8 -right-6 size-32 rounded-full bg-white/10" />
                      <div aria-hidden className="pointer-events-none absolute -right-10 -bottom-10 size-28 rounded-full bg-white/5" />
                      <div className="relative min-w-0 pr-14">
                        <h3 className="truncate text-[1.0625rem] font-semibold tracking-tight text-white">{item.name}</h3>
                        <p className="mt-0.5 truncate text-xs text-white/80">{t.taughtBy(item.teacher)}</p>
                      </div>
                    </div>

                    {/* Overlapping DP Avatar */}
                    <div className="relative -mt-7 flex justify-end px-5">
                      <span
                        aria-hidden
                        className="grid size-14 place-items-center rounded-full bg-fg text-base font-semibold text-on-fg ring-4 ring-sheet shadow-sm"
                      >
                        {initials(item.teacher)}
                      </span>
                    </div>

                    {/* Card Task / Assignment Area */}
                    <div className="flex flex-1 flex-col justify-between px-5 pt-1 pb-4">
                      {item.taskTitle ? (
                        <div className="space-y-1.5">
                          {(item.taskDue ?? taskBadge?.label) && (
                            <span
                              className={`inline-flex rounded-full px-2.5 py-0.5 text-[0.75rem] font-semibold ${taskBadge?.style ?? 'bg-sunk text-ink-2'}`}
                            >
                              {item.taskDue ?? taskBadge?.label}
                            </span>
                          )}
                          <p className="line-clamp-2 text-[0.9375rem] font-medium text-ink">
                            <MathText>{item.taskTitle}</MathText>
                          </p>
                        </div>
                      ) : (
                        <p className="text-[0.875rem] text-ink-3">{t.noTasksDue}</p>
                      )}
                    </div>
                  </Link>

                  {/* Card Footer */}
                  <div className="flex items-center justify-between gap-2 border-t border-rule px-5 py-3.5">
                    {item.code ? (
                      <span className="font-mono text-xs font-semibold tracking-wider text-ink">{item.code}</span>
                    ) : (
                      <span className="text-xs font-medium text-ink-3">{t.taughtBy(item.teacher)}</span>
                    )}
                    {!item.isSample && (
                      <Button variant="quiet" small onClick={() => setLeaving({ id: item.id, name: item.name, teacher: item.teacher })}>
                        {t.leave}
                      </Button>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </section>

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
    </div>
  )
}

function PerformanceCard({
  buckets,
  loading,
  error,
  retry,
}: {
  buckets: ChartBucket[]
  loading: boolean
  error: unknown
  retry: () => void
}) {
  const { t } = useLanguage()
  const [active, setActive] = useState<number | null>(null)
  const maxTotal = Math.max(1, ...buckets.map((b) => b.total))

  return (
    <section aria-labelledby="performance" className="flex min-h-[290px] flex-col rounded-[var(--radius-2xs)] border border-line bg-sheet p-5 shadow-[var(--shadow-xs)]">
      <h2 id="performance" className="text-[1.0625rem] font-semibold">
        {t.performance}
      </h2>
      {error ? (
        <LoadFailure error={error} retry={retry} />
      ) : loading ? (
        <Skeleton className="mt-4 h-48 w-full rounded-2xl" />
      ) : buckets.length === 0 ? (
        <div className="relative mt-4 flex flex-1 flex-col items-center justify-end py-4">
          <div aria-hidden className="grid h-36 w-full grid-cols-5 items-end gap-3 px-2 opacity-40">
            {[50, 72, 92, 62, 40].map((h, idx) => (
              <div key={idx} className="flex h-full items-end">
                <div className="w-full rounded-xl bg-sunk" style={{ height: `${h}%` }} />
              </div>
            ))}
          </div>
          <p className="mt-4 text-center text-[0.875rem] text-ink-3">{t.performanceEmpty}</p>
        </div>
      ) : (
        <div className="mt-6 grid h-52 grid-cols-[repeat(auto-fit,minmax(0,1fr))] items-end gap-3">
          {buckets.map((bucket, idx) => {
            const trackHeight = Math.max(18, Math.round((bucket.total / maxTotal) * 100))
            const fillHeight = bucket.total > 0 ? Math.round((bucket.solved / bucket.total) * 100) : 0
            const isActive = active === idx
            return (
              <div
                key={bucket.label}
                onMouseEnter={() => setActive(idx)}
                onMouseLeave={() => setActive(null)}
                className="relative flex h-full flex-col items-center justify-end gap-2"
              >
                {isActive && (
                  <div className="pointer-events-none absolute -top-2 z-10 rounded-xl border border-line bg-sheet px-2.5 py-1 text-xs whitespace-nowrap shadow-[var(--shadow-xs)]">
                    <span className="font-semibold text-ink tabular-nums">
                      {bucket.solved}/{bucket.total}
                    </span>{' '}
                    <span className="text-ink-3">{t.problemsSolvedLabel}</span>
                  </div>
                )}
                <div className="flex h-40 w-full items-end">
                  <div
                    className={`relative flex w-full items-end overflow-hidden rounded-xl transition-colors ${
                      isActive ? 'bg-pen-wash ring-1 ring-pen/30' : 'bg-sunk'
                    }`}
                    style={{ height: `${trackHeight}%` }}
                  >
                    {fillHeight > 0 && (
                      <div
                        className={`w-full rounded-t-xl transition-all ${isActive ? 'bg-fg' : 'bg-fg/80'}`}
                        style={{ height: `${fillHeight}%` }}
                      />
                    )}
                  </div>
                </div>
                <span className="w-full truncate text-center text-xs font-medium text-ink-3">{bucket.label}</span>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}

function KpiCard({
  icon,
  value,
  label,
  status,
  tone,
}: {
  icon: ReactNode
  value: number
  label: string
  status: string
  tone: 'green' | 'red' | 'muted'
}) {
  const toneClass = tone === 'green' ? 'text-green' : tone === 'red' ? 'text-red' : 'text-ink-3'
  return (
    <div className="flex min-h-[144px] flex-col justify-between rounded-[var(--radius-2xs)] border border-line bg-sheet p-5 shadow-[var(--shadow-xs)]">
      <span className="grid size-9 place-items-center rounded-xl bg-sunk text-ink-2 ring-1 ring-line">{icon}</span>
      <div className="mt-5">
        <dd className="text-3xl font-semibold tracking-tight tabular-nums">{value}</dd>
        <div className="mt-1 flex items-baseline justify-between gap-2">
          <dt className="text-[0.875rem] font-medium text-ink-3">{label}</dt>
          <span className={`text-xs font-semibold ${toneClass}`}>{status}</span>
        </div>
      </div>
    </div>
  )
}
