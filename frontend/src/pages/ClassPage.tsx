import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download, Link2, Pencil, RefreshCw, UserMinus } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { ClassAssignments } from '../components/ClassAssignments'
import { Timeline } from '../components/Timeline'
import { Button, buttonClass, Confirm, Dialog, ErrorNote, Field, LoadFailure, Loading, Select, Skeleton } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useTitle } from '../lib/session'
import type { ClassDashboard, Cluster, RosterRow, SubjectFilter, TimeRange } from '../lib/types'
import { ClusterPanel } from './ClusterPanel'
import { NotFound } from './Problems'

const RANGES: TimeRange[] = ['7', '30', '90', 'all']
const SUBJECTS: SubjectFilter[] = ['all', 'math', 'physics']

export function ClassPage() {
  const { id = '' } = useParams()
  const { t } = useLanguage()
  const [params, setParams] = useSearchParams()
  const days = RANGES.find((range) => range === params.get('days')) ?? '30'
  const subject = SUBJECTS.find((item) => item === params.get('subject')) ?? 'all'
  const slug = params.get('m')

  // Filters live in the address, so that a view can be bookmarked and Back closes the panel.
  const set = (key: string, value: string | null, replace = false) =>
    setParams(
      (now) => {
        const next = new URLSearchParams(now)
        if (value === null) next.delete(key)
        else next.set(key, value)
        return next
      },
      { replace, preventScrollReset: true },
    )

  const { data, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ['dashboard', id, days, subject],
    queryFn: () => api.dashboard(id, days, subject),
    placeholderData: keepPreviousData,
    staleTime: 0,
    refetchInterval: 60_000,
  })
  useTitle(data?.name)

  if (error && !data) {
    if (error instanceof ApiError && error.status === 404) return <NotFound />
    return <LoadFailure error={error} retry={() => void refetch()} />
  }
  if (!data) {
    return (
      <Loading>
        <Skeleton className="h-10 w-72" />
        <Skeleton className="mt-8 h-24" />
        <Skeleton className="mt-6 h-80" />
      </Loading>
    )
  }
  const opened = data.clusters.find((cluster) => cluster.misconception.slug === slug)
  return (
    <>
      <Header data={data} />
      <ClassAssignments classId={id} />
      {data.roster.length === 0 ? (
        <EmptyClass data={data} />
      ) : (
        <>
          <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-3">
            <Select
              inline
              label={t.period}
              value={days}
              onChange={(event) => set('days', event.target.value, true)}
              options={[
                { value: '7', label: t.last7 },
                { value: '30', label: t.last30 },
                { value: '90', label: t.last90 },
                { value: 'all', label: t.allTime },
              ]}
            />
            <Select
              inline
              label={t.subject}
              value={subject}
              onChange={(event) => set('subject', event.target.value, true)}
              options={[
                { value: 'all', label: t.allSubjects },
                { value: 'math', label: t.math },
                { value: 'physics', label: t.physics },
              ]}
            />
            {data.mistakes > 0 && (
              <a href={api.exportUrl(id, days, subject)} download className={`${buttonClass('secondary', true)} sm:ml-auto`}>
                <Download aria-hidden className="size-4" />
                {t.exportCsv}
              </a>
            )}
          </div>
          <div className={`transition-opacity duration-150 ${isPlaceholderData ? 'opacity-60' : ''}`}>
            <Totals data={data} />
            {data.clusters.length === 0 ? (
              <div className="mt-8 card px-6 py-10">
                <h2 className="text-xl">{t.noMistakesTitle}</h2>
                <p className="mt-1.5 text-ink-2">{t.noMistakesBody}</p>
              </div>
            ) : (
              <>
                <Misconceptions clusters={data.clusters} onOpen={(next) => set('m', next)} />
                <div className="mt-8 card p-5">
                  <Timeline days={data.timeline} />
                </div>
              </>
            )}
            <Roster classId={id} rows={data.roster} />
          </div>
        </>
      )}
      <ClusterPanel classId={id} slug={slug} cluster={opened} days={days} subject={subject} onClose={() => set('m', null)} />
    </>
  )
}

const inviteLink = (code: string) => `${window.location.origin}/join/${code}`

function CopyInvite({ code, primary }: { code: string; primary?: boolean }) {
  const { t } = useLanguage()
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle')
  const copy = () => {
    navigator.clipboard.writeText(inviteLink(code)).then(
      () => {
        setState('copied')
        window.setTimeout(() => setState('idle'), 2000)
      },
      () => setState('failed'),
    )
  }
  return (
    <div>
      <Button variant={primary ? 'primary' : 'secondary'} small={!primary} onClick={copy}>
        <Link2 aria-hidden className="size-4" />
        <span aria-live="polite">{state === 'copied' ? t.copied : t.copyInvite}</span>
      </Button>
      {state === 'failed' && (
        <p className="mt-2 text-[0.9375rem] break-all">
          {t.copyFailed} {inviteLink(code)}
        </p>
      )}
    </div>
  )
}

function Header({ data }: { data: ClassDashboard }) {
  const { t } = useLanguage()
  const client = useQueryClient()
  const [dialog, setDialog] = useState<'rename' | 'code' | null>(null)
  const [name, setName] = useState(data.name)
  const done = async () => {
    await client.invalidateQueries({ queryKey: ['dashboard', data.id] })
    void client.invalidateQueries({ queryKey: ['classes'] })
    setDialog(null)
  }
  const rename = useMutation({ mutationFn: () => api.renameClass(data.id, name), onSuccess: done })
  const changeCode = useMutation({ mutationFn: () => api.changeCode(data.id), onSuccess: done })
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (name.trim()) rename.mutate()
  }
  return (
    <header>
      <Link to="/" className="inline-flex items-center gap-1 rounded text-[0.9375rem] font-medium text-ink-2 hover:text-ink">
        <ChevronLeft aria-hidden className="size-4" />
        {t.allClasses}
      </Link>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-x-6 gap-y-4">
        <h1 className="min-w-0 text-3xl break-words sm:text-4xl">
          {data.name}
          <button
            type="button"
            onClick={() => {
              setName(data.name)
              setDialog('rename')
            }}
            aria-label={t.renameTitle}
            title={t.renameTitle}
            className="pressable ml-2 inline-grid size-9 place-items-center rounded-full align-middle text-ink-3 hover:bg-pen-wash hover:text-ink"
          >
            <Pencil aria-hidden className="size-4" />
          </button>
        </h1>
        <div className="flex flex-wrap items-center gap-2">
          <p className="mr-1 text-ink-2">
            {t.code} <span className="font-mono text-lg font-semibold tracking-widest text-ink">{data.join_code}</span>
          </p>
          <button
            type="button"
            onClick={() => setDialog('code')}
            aria-label={t.changeCode}
            title={t.changeCode}
            className="pressable grid size-9 place-items-center rounded-full text-ink-3 hover:bg-pen-wash hover:text-ink"
          >
            <RefreshCw aria-hidden className="size-4" />
          </button>
          {data.roster.length > 0 && <CopyInvite code={data.join_code} />}
        </div>
      </div>
      <Dialog open={dialog === 'rename'} onClose={() => setDialog(null)} title={t.renameTitle}>
        <form onSubmit={submit}>
          <Field label={t.className} value={name} onChange={(event) => setName(event.target.value)} maxLength={80} />
          <ErrorNote error={rename.error} className="mt-3" />
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDialog(null)}>
              {t.cancel}
            </Button>
            <Button type="submit" busy={rename.isPending} disabled={!name.trim()}>
              {t.save}
            </Button>
          </div>
        </form>
      </Dialog>
      <Confirm
        open={dialog === 'code'}
        onClose={() => setDialog(null)}
        title={t.changeCodeTitle}
        body={t.changeCodeBody}
        action={t.changeCode}
        busy={changeCode.isPending}
        error={changeCode.error}
        onConfirm={() => changeCode.mutate()}
      />
    </header>
  )
}

function EmptyClass({ data }: { data: ClassDashboard }) {
  const { t } = useLanguage()
  return (
    <div className="ruled mt-8 max-w-2xl card py-10 pr-6 pl-[4.75rem]">
      <h2 className="text-2xl">{t.emptyClassTitle}</h2>
      <p className="mt-2 text-ink-2">{t.emptyClassBody}</p>
      <p className="mt-6 font-mono text-4xl font-semibold tracking-[0.2em]">{data.join_code}</p>
      <div className="mt-6">
        <CopyInvite code={data.join_code} primary />
      </div>
    </div>
  )
}

function Totals({ data }: { data: ClassDashboard }) {
  const { t } = useLanguage()
  const fixed = data.mistakes ? `${Math.round((data.solved_after_mistake / data.mistakes) * 100)}%` : '–'
  const tiles = [
    { label: t.problemsChecked, value: data.checked },
    { label: t.rightFirst, value: data.right },
    { label: t.couldExplain, value: data.understood, note: t.ofStudents(data.right) },
    { label: t.activeStudents, value: data.active_students, note: t.ofStudents(data.roster.length) },
    { label: t.mistakesFound, value: data.mistakes },
    { label: t.fixedLater, value: fixed },
  ]
  return (
    <dl className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-[1.625rem] border border-line bg-rule shadow-lift sm:grid-cols-3">
      {tiles.map((tile) => (
        <div key={tile.label} className="flex flex-col-reverse justify-end bg-sheet px-5 py-4">
          <dd className="mt-0.5 text-3xl font-semibold">
            {tile.value}
            {tile.note && <span className="ml-1.5 text-base font-normal text-ink-3">{tile.note}</span>}
          </dd>
          <dt className="text-[0.9375rem] text-ink-2">{tile.label}</dt>
        </div>
      ))}
    </dl>
  )
}

function Change({ cluster }: { cluster: Cluster }) {
  const { t } = useLanguage()
  if (cluster.previous === null) return null
  if (cluster.previous === 0) return <span className="text-ink-2">{t.isNew}</span>
  const change = cluster.count - cluster.previous
  const label = change > 0 ? t.changeUp(change) : change < 0 ? t.changeDown(-change) : t.changeSame
  return (
    <span title={label} className={`inline-flex items-center gap-0.5 tabular-nums ${change > 0 ? 'text-red' : change < 0 ? 'text-green' : 'text-ink-3'}`}>
      {change > 0 && <ArrowUp aria-hidden className="size-4" />}
      {change < 0 && <ArrowDown aria-hidden className="size-4" />}
      <span aria-hidden>{change === 0 ? '=' : Math.abs(change)}</span>
      <span className="sr-only">{label}</span>
    </span>
  )
}

function Misconceptions({ clusters, onOpen }: { clusters: Cluster[]; onOpen: (slug: string) => void }) {
  const { t, pick } = useLanguage()
  const most = Math.max(...clusters.map((cluster) => cluster.count))
  const compares = clusters.some((cluster) => cluster.previous !== null)
  const columns = compares ? 'sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_5rem_5rem_1.25rem]' : 'sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_5rem_1.25rem]'
  return (
    <section aria-labelledby="misconceptions" className="mt-9">
      <h2 id="misconceptions" className="text-2xl">
        {t.misconceptions}
      </h2>
      <p className="mt-1 text-ink-2">{t.misconceptionsHint}</p>
      <div className="mt-4 overflow-hidden card">
        <div aria-hidden className={`hidden gap-5 border-b border-line px-5 py-2.5 text-[0.9375rem] text-ink-3 sm:grid ${columns}`}>
          <span>{t.colMisconception}</span>
          <span>{t.colMistakes}</span>
          <span>{t.colStudents}</span>
          {compares && <span>{t.colChange}</span>}
        </div>
        <ul>
          {clusters.map((cluster) => (
            <li key={cluster.misconception.slug} className="border-b border-rule last:border-b-0">
              <button
                type="button"
                onClick={() => onOpen(cluster.misconception.slug)}
                className={`grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-5 gap-y-2 px-5 py-4 text-left transition-colors hover:bg-sunk focus-visible:-outline-offset-2 ${columns}`}
              >
                <span className="min-w-0">
                  <span className="block font-semibold">{pick(cluster.misconception.name)}</span>
                  <span className="block truncate text-[0.9375rem] text-ink-3">
                    {cluster.topics.map(({ topic }) => pick(topic)).join(', ')}
                  </span>
                </span>
                <span className="flex items-center gap-2.5 max-sm:order-last max-sm:col-span-2">
                  <span aria-hidden className="h-4 min-w-1 rounded-r-[4px] bg-pen" style={{ width: `${(cluster.count / most) * 82}%` }} />
                  <span className="font-semibold tabular-nums">
                    {cluster.count}
                    <span className="sr-only"> {t.colMistakes}</span>
                  </span>
                </span>
                <span className="text-ink-2 tabular-nums max-sm:hidden">
                  {cluster.students}
                  <span className="sr-only"> {t.colStudents}</span>
                </span>
                {compares && (
                  <span className="max-sm:hidden">
                    <Change cluster={cluster} />
                  </span>
                )}
                <ChevronRight aria-hidden className="size-5 text-ink-3" />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}

function Roster({ classId, rows }: { classId: string; rows: RosterRow[] }) {
  const { t, pick, date } = useLanguage()
  const client = useQueryClient()
  const [removing, setRemoving] = useState<RosterRow | null>(null)
  const remove = useMutation({
    mutationFn: (studentId: string) => api.removeStudent(classId, studentId),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['dashboard', classId] })
      setRemoving(null)
    },
  })
  return (
    <section aria-labelledby="roster" className="mt-9">
      <h2 id="roster" className="text-2xl">
        {t.roster}
      </h2>
      <div className="relative mt-4 overflow-x-auto card">
        <table className="w-full min-w-lg text-left">
          <thead className="text-[0.9375rem] text-ink-3">
            <tr className="border-b border-line [&>th]:px-3 [&>th]:py-2.5 [&>th]:font-normal [&>th:first-child]:pl-5 @3xl/main:[&>th]:px-5">
              <th scope="col">{t.colName}</th>
              <th scope="col" className="text-right">{t.colChecked}</th>
              <th scope="col" className="text-right">{t.colMistakes}</th>
              <th scope="col" className="text-right">{t.colFixed}</th>
              <th scope="col" className="text-right">{t.colExplained}</th>
              <th scope="col" className="@max-3xl/main:hidden">
                {t.colTop}
              </th>
              <th scope="col">{t.colActive}</th>
              <th scope="col">
                <span className="sr-only">{t.remove}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b border-rule last:border-b-0 [&>td]:px-3 [&>td]:py-3 [&>th]:py-3 [&>th]:pl-5 [&>th]:pr-3 @3xl/main:[&>td]:px-5">
                <th scope="row" title={row.name} className="max-w-52 font-semibold">
                  <span className="block truncate">{row.name}</span>
                  <span className="block text-[0.9375rem] font-normal text-ink-3 @3xl/main:hidden">{pick(row.top_misconception)}</span>
                </th>
                <td className="text-right tabular-nums">{row.checked}</td>
                <td className="text-right tabular-nums">{row.mistakes}</td>
                <td className="text-right tabular-nums">{row.solved}</td>
                <td className="text-right whitespace-nowrap tabular-nums">{row.right ? t.ofRight(row.understood, row.right) : '–'}</td>
                <td className="text-ink-2 @max-3xl/main:hidden">{pick(row.top_misconception) || '–'}</td>
                <td className="whitespace-nowrap text-ink-2">{row.last_active ? date(row.last_active) : t.never}</td>
                <td className="w-12 !pl-0">
                  <button
                    type="button"
                    onClick={() => setRemoving(row)}
                    aria-label={t.removeStudentLabel(row.name)}
                    title={t.removeStudentLabel(row.name)}
                    className="pressable grid size-9 place-items-center rounded-full text-ink-3 hover:bg-red-wash hover:text-red"
                  >
                    <UserMinus aria-hidden className="size-4" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Confirm
        open={removing !== null}
        onClose={() => setRemoving(null)}
        title={t.removeTitle(removing?.name ?? '')}
        body={t.removeBody}
        action={t.remove}
        busy={remove.isPending}
        error={remove.error}
        onConfirm={() => removing && remove.mutate(removing.id)}
      />
    </section>
  )
}
