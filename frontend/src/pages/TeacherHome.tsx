import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, BookOpen, ChevronRight, FolderPlus, MessageSquare, Mic, Search, TrendingDown, Users, X } from 'lucide-react'
import { useMemo, useState, type ReactNode, type SyntheticEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button, Dialog, ErrorNote, Field, LoadFailure, Loading, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { BANNER_THEMES, initials } from '../lib/classrooms'
import { useLanguage } from '../lib/language'
import { useTitle } from '../lib/session'
import type { Bilingual, TeacherClass } from '../lib/types'

interface SampleChapterGap {
  id: string
  subject: Bilingual
  chapter: Bilingual
  students: number
  accuracy: number
}

interface SampleStudentQuery {
  id: string
  student: string
  className: Bilingual
  question: Bilingual
  when: Bilingual
  hasVoice?: boolean
}

const SAMPLE_CHAPTERS: SampleChapterGap[] = [
  {
    id: 'ch-1',
    subject: { en: 'Mathematics', hi: 'गणित' },
    chapter: { en: 'Quadratic Equations', hi: 'द्विघात समीकरण' },
    students: 14,
    accuracy: 58,
  },
  {
    id: 'ch-2',
    subject: { en: 'Physics', hi: 'भौतिकी' },
    chapter: { en: 'Kinematics & Motion', hi: 'गतिकी और गति' },
    students: 11,
    accuracy: 64,
  },
  {
    id: 'ch-3',
    subject: { en: 'Mathematics', hi: 'गणित' },
    chapter: { en: 'Matrices & Determinants', hi: 'आव्यूह और सारणिक' },
    students: 9,
    accuracy: 71,
  },
  {
    id: 'ch-4',
    subject: { en: 'Physics', hi: 'भौतिकी' },
    chapter: { en: 'Laws of Motion', hi: 'गति के नियम' },
    students: 7,
    accuracy: 76,
  },
  {
    id: 'ch-5',
    subject: { en: 'Chemistry', hi: 'रसायन' },
    chapter: { en: 'Mole Concept', hi: 'मोल अवधारणा' },
    students: 5,
    accuracy: 82,
  },
]

const SAMPLE_QUERIES: SampleStudentQuery[] = [
  {
    id: 'q-1',
    student: 'Asha Rao',
    className: { en: 'Class 10-B: Mathematics', hi: 'कक्षा 10-B: गणित' },
    question: { en: 'Why did -6 flip sign when moving across =?', hi: 'बराबर के पार जाने पर -6 का चिह्न क्यों बदला?' },
    when: { en: '10 mins ago', hi: '10 मिनट पहले' },
    hasVoice: true,
  },
  {
    id: 'q-2',
    student: 'Rohan Sharma',
    className: { en: 'Class 10-B: Physics', hi: 'कक्षा 10-B: भौतिकी' },
    question: { en: 'Do I convert 72 km/h to m/s before using v² = u² + 2as?', hi: 'क्या v² = u² + 2as से पहले 72 km/h को m/s में बदलना है?' },
    when: { en: '35 mins ago', hi: '35 मिनट पहले' },
  },
  {
    id: 'q-3',
    student: 'Diya Patel',
    className: { en: 'Class 10-B: Mathematics', hi: 'कक्षा 10-B: गणित' },
    question: { en: 'Cofactor sign rule on row 2 of a 3×3 determinant', hi: '3×3 सारणिक की दूसरी पंक्ति में सहखंड चिह्न नियम' },
    when: { en: '2 hours ago', hi: '2 घंटे पहले' },
    hasVoice: true,
  },
  {
    id: 'q-4',
    student: 'Kabir Mehta',
    className: { en: 'Class 10-B: Chemistry', hi: 'कक्षा 10-B: रसायन' },
    question: { en: 'How to spot the limiting reagent in step 3?', hi: 'तीसरे चरण में सीमित अभिकर्मक कैसे पहचानें?' },
    when: { en: 'Yesterday', hi: 'कल' },
  },
]

const SAMPLE_TEACHER_CLASSES: TeacherClass[] = [
  {
    id: 'sample-c1',
    name: 'Class 10-B: Mathematics',
    join_code: 'MTH10B',
    students: 34,
    mistakes_this_week: 14,
    top_misconception: { en: 'Sign flip across =', hi: 'बराबर के पार चिह्न गलती' },
  },
  {
    id: 'sample-c2',
    name: 'Class 10-B: Physics',
    join_code: 'PHY10B',
    students: 31,
    mistakes_this_week: 11,
    top_misconception: { en: 'Unit conversion (km/h to m/s)', hi: 'इकाई रूपांतरण (km/h से m/s)' },
  },
  {
    id: 'sample-c3',
    name: 'Class 10-B: Chemistry',
    join_code: 'CHM10B',
    students: 29,
    mistakes_this_week: 3,
    top_misconception: { en: 'Stoichiometric ratio', hi: 'रससमीकरण अनुपात' },
  },
]

export function TeacherHome() {
  const { t, pick } = useLanguage()
  useTitle(t.yourClassesTitle)
  const [creating, setCreating] = useState(false)
  const [sampleMode, setSampleMode] = useState(false)
  const [classQuery, setClassQuery] = useState('')
  const classes = useQuery({ queryKey: ['classes'], queryFn: api.classes, staleTime: 0 })

  const liveItems = useMemo(() => classes.data ?? [], [classes.data])
  const activeItems = sampleMode ? SAMPLE_TEACHER_CLASSES : liveItems
  const totalStudents = activeItems.reduce((sum, item) => sum + item.students, 0)
  const weeklyMistakes = activeItems.reduce((sum, item) => sum + item.mistakes_this_week, 0)
  const pendingQueries = sampleMode ? SAMPLE_QUERIES.length : 0

  const chapterGaps = useMemo(() => {
    if (sampleMode) {
      return SAMPLE_CHAPTERS.map((item) => ({
        id: item.id,
        subject: pick(item.subject),
        chapter: pick(item.chapter),
        students: item.students,
        accuracy: item.accuracy,
      }))
    }
    return liveItems
      .filter((item) => item.top_misconception && item.mistakes_this_week > 0)
      .map((item) => ({
        id: item.id,
        subject: item.name,
        chapter: pick(item.top_misconception),
        students: item.mistakes_this_week,
        accuracy: Math.max(35, 100 - item.mistakes_this_week * 5),
      }))
  }, [sampleMode, liveItems, pick])

  const filteredClasses = useMemo(() => {
    const query = classQuery.trim().toLowerCase()
    if (!query) return activeItems
    return activeItems.filter(
      (item) => item.name.toLowerCase().includes(query) || item.join_code.toLowerCase().includes(query),
    )
  }, [activeItems, classQuery])

  if (classes.error && !classes.data) return <LoadFailure error={classes.error} retry={() => void classes.refetch()} />

  return (
    <div className="space-y-6">
      {/* Greeting row + Sample Data toggle + Create class */}
      <div className="flex flex-wrap items-center justify-between gap-4 pt-1 pb-2">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{t.hello(t.teacher)}</h1>
        <div className="flex flex-wrap items-center gap-2.5">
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
          <Button small onClick={() => setCreating(true)}>
            <FolderPlus aria-hidden className="size-4" />
            {t.createClass}
          </Button>
        </div>
      </div>

      {/* Top 4 Teacher KPI Cards */}
      <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <TeacherKpiCard
          icon={<BookOpen aria-hidden className="size-4" />}
          value={activeItems.length}
          label={t.totalClassesLabel}
          status={t.activeStatus}
          tone="green"
        />
        <TeacherKpiCard
          icon={<Users aria-hidden className="size-4" />}
          value={totalStudents}
          label={t.totalStudentsLabel}
          status={t.enrolledStatus}
          tone="muted"
        />
        <TeacherKpiCard
          icon={<MessageSquare aria-hidden className="size-4" />}
          value={pendingQueries}
          label={t.pendingQueriesLabel}
          status={pendingQueries > 0 ? t.needsReplyStatus : t.allClear}
          tone={pendingQueries > 0 ? 'red' : 'green'}
        />
        <TeacherKpiCard
          icon={<AlertTriangle aria-hidden className="size-4" />}
          value={weeklyMistakes}
          label={t.needsPracticeLabel}
          status={weeklyMistakes > 0 ? t.actionRequired : t.allClear}
          tone={weeklyMistakes > 0 ? 'red' : 'green'}
        />
      </dl>

      {/* 2-Column Row: Chapters needing practice & Student queries */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Left: Chapters needing practice */}
        <section
          aria-labelledby="chapters-practice"
          className="flex min-h-[290px] flex-col rounded-[var(--radius-2xs)] border border-line bg-sheet p-5 shadow-[var(--shadow-xs)]"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 id="chapters-practice" className="text-[1.0625rem] font-semibold">
              {t.chaptersPracticeTitle}
            </h2>
            {chapterGaps.length > 0 && (
              <span className="rounded-full border border-line bg-sunk px-2.5 py-0.5 text-xs font-medium text-ink-2 tabular-nums">
                {chapterGaps.length}
              </span>
            )}
          </div>
          {chapterGaps.length === 0 ? (
            <div className="grid flex-1 place-items-center py-10 text-center">
              <div className="max-w-xs space-y-2">
                <TrendingDown aria-hidden className="mx-auto size-5 text-ink-3" />
                <p className="text-[0.9375rem] text-ink-3">{t.chaptersPracticeEmpty}</p>
              </div>
            </div>
          ) : (
            <ul className="mt-4 space-y-4">
              {chapterGaps.map((item) => (
                <li key={item.id}>
                  <div className="flex items-baseline justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-medium text-ink-3">{item.subject}</p>
                      <p className="truncate text-[0.9375rem] font-semibold text-ink">{item.chapter}</p>
                    </div>
                    <div className="shrink-0 text-right">
                      <span className="rounded-full bg-red-wash px-2.5 py-0.5 text-xs font-semibold text-red tabular-nums">
                        {item.accuracy}%
                      </span>
                      <p className="mt-0.5 text-[0.75rem] text-ink-3">{t.studentsStruggling(item.students)}</p>
                    </div>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-sunk">
                    <div className="h-full rounded-full bg-fg transition-[width] duration-300" style={{ width: `${item.accuracy}%` }} />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Right: Student queries */}
        <section
          aria-labelledby="student-queries"
          className="flex min-h-[290px] flex-col rounded-[var(--radius-2xs)] border border-line bg-sheet p-5 shadow-[var(--shadow-xs)]"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 id="student-queries" className="text-[1.0625rem] font-semibold">
              {t.studentQueriesTitle}
            </h2>
            {sampleMode && (
              <span className="rounded-full border border-line bg-sunk px-2.5 py-0.5 text-xs font-medium text-ink-2 tabular-nums">
                {SAMPLE_QUERIES.length}
              </span>
            )}
          </div>
          {!sampleMode ? (
            <div className="grid flex-1 place-items-center py-10 text-center">
              <div className="max-w-xs space-y-2">
                <MessageSquare aria-hidden className="mx-auto size-5 text-ink-3" />
                <p className="text-[0.9375rem] text-ink-3">{t.studentQueriesEmpty}</p>
              </div>
            </div>
          ) : (
            <ul className="mt-4 divide-y divide-rule">
              {SAMPLE_QUERIES.map((query) => (
                <li key={query.id} className="flex items-start gap-3 py-2.5 first:pt-0 last:pb-0">
                  <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-fg text-xs font-semibold text-on-fg">
                    {initials(query.student)}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <p className="text-[0.875rem] font-semibold text-ink">{query.student}</p>
                      <span className="text-xs text-ink-3">{pick(query.when)}</span>
                    </div>
                    <p className="mt-0.5 text-[0.875rem] text-ink-2">{pick(query.question)}</p>
                    <div className="mt-1 flex flex-wrap items-center gap-2">
                      <span className="text-xs text-ink-3">{pick(query.className)}</span>
                      {query.hasVoice && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-sunk px-2 py-0.5 text-[0.7rem] font-medium text-ink-2">
                          <Mic aria-hidden className="size-3" />
                          <span>{t.voiceAttached}</span>
                        </span>
                      )}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Standalone "Your classes" heading + search bar directly on page background */}
      <section aria-labelledby="teacher-classes" className="space-y-4 pt-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <h2 id="teacher-classes" className="text-xl font-semibold tracking-tight text-ink">
              {t.yourClassesTitle}
            </h2>
            {filteredClasses.length > 0 && (
              <span className="rounded-full border border-line bg-sheet px-2.5 py-0.5 text-xs font-medium text-ink-2 tabular-nums">
                {filteredClasses.length}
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

        {classes.isPending && !sampleMode ? (
          <Loading>
            <div className="grid gap-5 md:grid-cols-3">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-56 rounded-[var(--radius-2xs)]" />
              ))}
            </div>
          </Loading>
        ) : activeItems.length === 0 ? (
          <div className="max-w-2xl rounded-[var(--radius-2xs)] border border-line bg-sheet p-6 shadow-[var(--shadow-xs)] sm:p-8">
            <h2 className="text-2xl font-semibold">{t.noClassesTitle}</h2>
            <p className="mt-2 text-ink-2">{t.noClassesBody}</p>
            <CreateClass className="mt-6" />
          </div>
        ) : filteredClasses.length === 0 ? (
          <div className="flex min-h-[140px] items-center justify-center gap-3 rounded-[var(--radius-2xs)] border border-line bg-sheet px-5 py-6 text-ink-3 shadow-[var(--shadow-xs)]">
            <BookOpen aria-hidden className="size-5 shrink-0" />
            <p className="text-[0.9375rem]">{t.noMatchingClasses}</p>
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-5 md:grid-cols-3">
            {filteredClasses.map((item, idx) => (
              <ClassCard key={item.id} item={item} banner={BANNER_THEMES[idx % BANNER_THEMES.length] ?? ''} isSample={sampleMode} />
            ))}
          </ul>
        )}
      </section>

      <Dialog open={creating} onClose={() => setCreating(false)} title={t.createClass}>
        <CreateClass />
      </Dialog>
    </div>
  )
}

function TeacherKpiCard({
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

function ClassCard({ item, banner, isSample }: { item: TeacherClass; banner: string; isSample: boolean }) {
  const { t, pick } = useLanguage()
  const content = (
    <>
      <div className={`relative flex h-24 flex-col justify-start overflow-hidden px-5 pt-4 pb-3 text-white ${banner}`}>
        <div aria-hidden className="pointer-events-none absolute -top-8 -right-6 size-32 rounded-full bg-white/10" />
        <div aria-hidden className="pointer-events-none absolute -right-10 -bottom-10 size-28 rounded-full bg-white/5" />
        <div className="relative min-w-0">
          <h3 className="truncate text-[1.0625rem] font-semibold tracking-tight text-white">{item.name}</h3>
          <p className="mt-0.5 inline-flex items-center gap-1.5 text-xs text-white/85">
            <Users aria-hidden className="size-3.5" />
            <span>{t.studentsCount(item.students)}</span>
          </p>
        </div>
      </div>

      <div className="flex flex-1 flex-col justify-between px-5 py-4">
        <div className="space-y-1">
          <p className={item.mistakes_this_week ? 'text-[0.9375rem] font-semibold text-ink' : 'text-[0.875rem] text-ink-3'}>
            {item.mistakes_this_week ? t.mistakesThisWeek(item.mistakes_this_week) : t.noMistakesThisWeek}
          </p>
          {item.top_misconception && (
            <p className="truncate text-xs text-ink-3">
              {t.mostCommon}: {pick(item.top_misconception)}
            </p>
          )}
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 border-t border-rule px-5 py-3.5">
        <span className="font-mono text-xs font-semibold tracking-wider text-ink">{item.join_code}</span>
        {!isSample && <ChevronRight aria-hidden className="size-4 text-ink-3" />}
      </div>
    </>
  )

  if (isSample) {
    return (
      <li className="flex min-h-[220px] flex-col overflow-hidden rounded-[var(--radius-2xs)] border border-line bg-sheet shadow-[var(--shadow-xs)]">
        {content}
      </li>
    )
  }

  return (
    <li>
      <Link
        to={`/class/${item.id}`}
        className="pressable flex min-h-[220px] flex-col overflow-hidden rounded-[var(--radius-2xs)] border border-line bg-sheet shadow-[var(--shadow-xs)] transition-colors hover:border-ink-3"
      >
        {content}
      </Link>
    </li>
  )
}

function CreateClass({ className = '' }: { className?: string }) {
  const { t } = useLanguage()
  const client = useQueryClient()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const create = useMutation({
    mutationFn: api.createClass,
    onSuccess: (item) => {
      void client.invalidateQueries({ queryKey: ['classes'] })
      void navigate(`/class/${item.id}`)
    },
  })
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (name.trim()) create.mutate(name)
  }
  return (
    <form onSubmit={submit} className={className}>
      <Field label={t.className} value={name} onChange={(event) => setName(event.target.value)} placeholder={t.classNamePlaceholder} maxLength={80} autoFocus />
      <ErrorNote error={create.error} className="mt-3" />
      <Button type="submit" className="mt-4" busy={create.isPending} disabled={!name.trim()}>
        {t.create}
      </Button>
    </form>
  )
}
