import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type SyntheticEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button, Dialog, ErrorNote, Field, LoadFailure, Loading, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useTitle } from '../lib/session'
import type { TeacherClass } from '../lib/types'

export function TeacherHome() {
  const { t } = useLanguage()
  useTitle(t.yourClassesTitle)
  const [creating, setCreating] = useState(false)
  const classes = useQuery({ queryKey: ['classes'], queryFn: api.classes, staleTime: 0 })

  if (classes.error && !classes.data) return <LoadFailure error={classes.error} retry={() => void classes.refetch()} />
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl sm:text-4xl">{t.yourClassesTitle}</h1>
        {classes.data && classes.data.length > 0 && <Button onClick={() => setCreating(true)}>{t.createClass}</Button>}
      </div>
      {classes.isPending && (
        <Loading>
          <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {[0, 1].map((i) => (
              <Skeleton key={i} className="h-44" />
            ))}
          </div>
        </Loading>
      )}
      {classes.data?.length === 0 && (
        <div className="ruled mt-8 max-w-2xl rounded-xl bg-sheet py-10 pr-6 pl-[4.75rem] shadow-lift">
          <h2 className="text-2xl">{t.noClassesTitle}</h2>
          <p className="mt-2 text-ink-2">{t.noClassesBody}</p>
          <CreateClass className="mt-6" />
        </div>
      )}
      {classes.data && classes.data.length > 0 && (
        <ul className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {classes.data.map((item) => (
            <ClassCard key={item.id} item={item} />
          ))}
        </ul>
      )}
      <Dialog open={creating} onClose={() => setCreating(false)} title={t.createClass}>
        <CreateClass />
      </Dialog>
    </>
  )
}

function ClassCard({ item }: { item: TeacherClass }) {
  const { t, pick } = useLanguage()
  return (
    <li>
      <Link to={`/class/${item.id}`} className="pressable flex h-full flex-col rounded-xl bg-sheet p-5 shadow-lift hover:bg-sunk">
        <h2 className="text-xl break-words">{item.name}</h2>
        <p className="mt-1 text-ink-2">{t.studentsCount(item.students)}</p>
        <div className="mt-5 flex-1">
          <p className={item.mistakes_this_week ? 'font-semibold' : 'text-ink-2'}>
            {item.mistakes_this_week ? t.mistakesThisWeek(item.mistakes_this_week) : t.noMistakesThisWeek}
          </p>
          {item.top_misconception && (
            <p className="text-ink-2">
              {t.mostCommon}: {pick(item.top_misconception)}
            </p>
          )}
        </div>
        <p className="mt-5 text-[0.9375rem] text-ink-3">
          {t.code} <span className="font-mono tracking-wider text-ink-2">{item.join_code}</span>
        </p>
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
