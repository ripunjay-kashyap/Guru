import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { Assigned } from '../components/Assigned'
import { Avatar, Banner, Count } from '../components/dashboard'
import { Button, Confirm, LoadFailure, Loading, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { byDueDate, useAssignments } from '../lib/assignments'
import { useLanguage } from '../lib/language'
import { useEnter, useTitle } from '../lib/session'
import type { Me } from '../lib/types'
import { NotFound } from './Problems'

export function StudentClass({ me }: { me: Me }) {
  const { id } = useParams()
  const { t } = useLanguage()
  const enter = useEnter()
  const navigate = useNavigate()
  const [leaving, setLeaving] = useState(false)
  const index = me.classes.findIndex((item) => item.id === id)
  const classroom = me.classes[index]
  useTitle(classroom?.name)
  const { data, error, refetch } = useAssignments(classroom !== undefined)
  const leave = useMutation({
    mutationFn: api.leaveClass,
    onSuccess: async (next) => {
      await navigate('/')
      enter(next)
    },
  })
  if (!classroom) return <NotFound />

  // What is left to do, and below it what is finished.
  const items = (data ?? []).filter((item) => item.class_id === id).sort((a, b) => Number(a.state === 'done') - Number(b.state === 'done') || byDueDate(a, b))
  return (
    <div className="space-y-8">
      <header className="card overflow-hidden">
        <Banner index={index} className="px-6 pt-7 pb-12">
          <h1 className="text-3xl break-words">{classroom.name}</h1>
        </Banner>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3 px-6 pb-5">
          <Avatar name={classroom.teacher} className="relative -mt-6 size-16 text-lg ring-4 ring-sheet" />
          <p className="min-w-0 flex-1 pt-3 text-ink-2">{t.taughtBy(classroom.teacher)}</p>
          <Button variant="secondary" small className="mt-3" onClick={() => setLeaving(true)}>
            {t.leave}
          </Button>
        </div>
      </header>
      <section aria-labelledby="assignments">
        <div className="mb-4 flex items-center gap-2.5">
          <h2 id="assignments" className="text-xl">
            {t.assignments}
          </h2>
          {items.length > 0 && <Count>{items.length}</Count>}
        </div>
        {error && !data && <LoadFailure error={error} retry={() => void refetch()} />}
        {!data && !error && (
          <Loading>
            <Skeleton className="h-52" />
          </Loading>
        )}
        {data && (items.length > 0 ? <Assigned items={items} /> : <p className="card px-5 py-6 text-ink-2">{t.noAssignments}</p>)}
      </section>
      <Confirm
        open={leaving}
        onClose={() => setLeaving(false)}
        title={t.leaveTitle(classroom.name)}
        body={t.leaveBody}
        action={t.leave}
        busy={leave.isPending}
        error={leave.error}
        onConfirm={() => leave.mutate(classroom.id)}
      />
    </div>
  )
}
