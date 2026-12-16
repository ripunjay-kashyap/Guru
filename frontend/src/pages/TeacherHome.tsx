import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, BookOpen, CheckCircle2, MessageSquare, TrendingUp, Users } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { CreateClass, CreateClassDialog } from '../components/ClassDialogs'
import { Avatar, Banner, Count, Empty, Kpi, Kpis, Panel } from '../components/dashboard'
import { MathText } from '../components/MathText'
import { Button, LoadFailure, Loading, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useTitle } from '../lib/session'
import type { Me, TeacherClass, TeacherOverview } from '../lib/types'

export function TeacherHome({ me }: { me: Me }) {
  const { t } = useLanguage()
  useTitle(t.dashboard)
  const [creating, setCreating] = useState(false)
  const classes = useQuery({ queryKey: ['classes'], queryFn: api.classes, staleTime: 0 })
  const has = classes.data !== undefined && classes.data.length > 0
  const overview = useQuery({ queryKey: ['overview'], queryFn: api.overview, enabled: has, staleTime: 0, refetchInterval: 60_000 })

  if (classes.error && !classes.data) return <LoadFailure error={classes.error} retry={() => void classes.refetch()} />
  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl sm:text-4xl">{t.hello(me.name.split(' ')[0] ?? me.name)}</h1>
        {has && <Button onClick={() => setCreating(true)}>{t.createClass}</Button>}
      </div>
      {(classes.isPending || (has && overview.isPending)) && (
        <Loading>
          <Skeleton className="h-36" />
          <Skeleton className="mt-8 h-60" />
        </Loading>
      )}
      {classes.data?.length === 0 && (
        <div className="card max-w-2xl p-7">
          <h2 className="text-2xl">{t.noClassesTitle}</h2>
          <p className="mt-2 text-ink-2">{t.noClassesBody}</p>
          <CreateClass className="mt-6" />
        </div>
      )}
      {has && overview.error && !overview.data && <LoadFailure error={overview.error} retry={() => void overview.refetch()} />}
      {has && overview.data && <Overview data={overview.data} classes={classes.data.length} />}
      {has && (
        <section aria-labelledby="classes">
          <div className="mb-4 flex items-center gap-2.5">
            <h2 id="classes" className="text-xl">
              {t.yourClassesTitle}
            </h2>
            <Count>{classes.data.length}</Count>
          </div>
          <ul className="grid gap-5 @xl/main:grid-cols-2 @4xl/main:grid-cols-3">
            {classes.data.map((item, i) => (
              <ClassCard key={item.id} item={item} index={i} />
            ))}
          </ul>
        </section>
      )}
      <CreateClassDialog open={creating} onClose={() => setCreating(false)} />
    </div>
  )
}

function Overview({ data, classes }: { data: TeacherOverview; classes: number }) {
  const { t, pick, date } = useLanguage()
  return (
    <>
      <Kpis>
        <Kpi icon={<BookOpen />} value={classes} label={t.classesLabel} note={t.yourClassesTitle} tone="muted" />
        <Kpi icon={<Users />} value={data.students} label={t.studentsLabel} note={t.acrossClasses} tone="muted" />
        <Kpi icon={<CheckCircle2 />} value={data.done_this_week} label={t.handedIn} note={t.assignmentsDone} tone="green" />
        <Kpi icon={<AlertTriangle />} value={data.need_practice} label={t.needPractice} note={data.need_practice ? t.studentsStuck : t.allClear} tone={data.need_practice ? 'red' : 'green'} />
      </Kpis>
      <div className="grid gap-5 @3xl/main:grid-cols-2">
        <Panel id="chapters" title={t.chaptersTitle} count={data.chapters.length}>
          {data.chapters.length === 0 ? (
            <Empty icon={<TrendingUp aria-hidden />}>{t.chaptersEmpty}</Empty>
          ) : (
            <ul className="space-y-4">
              {data.chapters.map((chapter) => {
                const right = Math.round((chapter.right / chapter.checked) * 100)
                const minRight = Math.min(...data.chapters.map((c) => Math.round((c.right / c.checked) * 100)))
                const needsWork = right < 65 || (data.chapters.length > 1 && right === minRight && minRight < 100)
                return (
                  <li key={chapter.topic.en}>
                    <div className="flex items-end justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm text-ink-3">{chapter.subject === 'math' ? t.math : t.physics}</p>
                        <p className="truncate font-semibold">{pick(chapter.topic)}</p>
                      </div>
                      <span
                        className={`inline-flex shrink-0 rounded-full px-2.5 py-0.5 text-sm font-semibold tabular-nums ${
                          needsWork ? 'bg-red-wash text-red' : 'bg-apple-blue-wash text-apple-blue'
                        }`}
                      >
                        {t.rightPercent(right)}
                      </span>
                    </div>
                    <div aria-hidden className="mt-2 h-1.5 overflow-hidden rounded-full bg-sunk">
                      <div
                        className={`h-full rounded-full transition-[width] duration-300 ${needsWork ? 'bg-red' : 'bg-apple-blue'}`}
                        style={{ width: `${right}%` }}
                      />
                    </div>
                    <p className="mt-1.5 text-sm text-ink-2">{t.studentsStuckIn(chapter.students)}</p>
                  </li>
                )
              })}
            </ul>
          )}
        </Panel>
        <Panel id="questions" title={t.questionsTitle} count={data.questions.length}>
          {data.questions.length === 0 ? (
            <Empty icon={<MessageSquare aria-hidden />}>{t.questionsEmpty}</Empty>
          ) : (
            <ul className="divide-y divide-rule">
              {data.questions.map((question) => (
                <li key={question.id} className="flex items-start gap-3 py-3 first:pt-1">
                  <Avatar name={question.student} className="mt-0.5 size-8 text-xs" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline justify-between gap-3">
                      <p className="truncate font-semibold">{question.student}</p>
                      <p className="shrink-0 text-sm text-ink-3">{date(question.created_at)}</p>
                    </div>
                    <p className="mt-0.5 line-clamp-3 break-words">
                      <MathText>{question.text}</MathText>
                    </p>
                    <Link to={`/class/${question.class_id}`} className="mt-1 block truncate text-sm text-ink-3 underline-offset-2 hover:text-ink hover:underline">
                      {question.assignment} · {question.class_name}
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </>
  )
}

function ClassCard({ item, index }: { item: TeacherClass; index: number }) {
  const { t, pick } = useLanguage()
  return (
    <li>
      <Link to={`/class/${item.id}`} className="card pressable flex h-full flex-col overflow-hidden hover:border-ink-3">
        <Banner index={index} className="h-24 px-5 pt-4">
          <h3 className="truncate text-[1.0625rem]">{item.name}</h3>
          <p className="text-sm text-white/85">{t.studentsCount(item.students)}</p>
        </Banner>
        <div className="flex-1 px-5 py-4">
          <p className={item.mistakes_this_week ? 'font-semibold' : 'text-ink-2'}>{item.mistakes_this_week ? t.mistakesThisWeek(item.mistakes_this_week) : t.noMistakesThisWeek}</p>
          {item.top_misconception && (
            <p className="text-ink-2">
              {t.mostCommon}: {pick(item.top_misconception)}
            </p>
          )}
        </div>
        <p className="flex items-center justify-between gap-3 border-t border-rule px-5 py-3 text-[0.9375rem]">
          <span className="text-ink-3">
            {t.code} <span className="font-mono tracking-wider text-ink-2">{item.join_code}</span>
          </span>
          <span className="font-semibold">{t.openClass}</span>
        </p>
      </Link>
    </li>
  )
}
