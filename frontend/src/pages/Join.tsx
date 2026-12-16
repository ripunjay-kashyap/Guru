import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { Link, Navigate, useParams } from 'react-router'
import { buttonClass, ErrorNote, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { AUTH_HIDDEN, useAutoEnterRole, useEnter, useMe, useTitle } from '../lib/session'

/** Where a teacher's invite link leads. */
export function Join() {
  const { t } = useLanguage()
  const { code = '' } = useParams()
  const { data: me } = useMe()
  const enter = useEnter()
  useTitle(t.joinClass)
  const auto = useAutoEnterRole('student', AUTH_HIDDEN && (me === null || me?.role === 'teacher'))
  const join = useMutation({ mutationFn: api.joinClass, onSuccess: enter })
  const { mutate } = join
  const started = useRef(false)

  useEffect(() => {
    if (me?.role === 'student' && !started.current) {
      started.current = true
      mutate(code)
    }
  }, [me, code, mutate])

  if (!AUTH_HIDDEN && me === null) return <Navigate to={`/signup?role=student&code=${encodeURIComponent(code)}`} replace />
  if ((!AUTH_HIDDEN && me?.role === 'teacher') || join.isSuccess) return <Navigate to="/" replace />
  const failure = join.error ?? auto.error
  return (
    <div className="mx-auto max-w-md py-24 text-center">
      {failure ? (
        <>
          <ErrorNote error={failure} className="text-left" />
          <Link to="/" className={`${buttonClass('secondary')} mt-6`}>
            {t.goHome}
          </Link>
        </>
      ) : (
        <div role="status">
          <Spinner className="mx-auto size-7 text-pen" />
          <span className="sr-only">{t.loading}</span>
        </div>
      )}
    </div>
  )
}
