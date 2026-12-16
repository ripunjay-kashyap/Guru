import { useMutation } from '@tanstack/react-query'
import { Link } from 'react-router'
import { Sheet } from '../components/Sheet'
import { Button, buttonClass, ErrorNote } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useEnter, useTitle } from '../lib/session'

const DEMO = [
  { text: '$2(x - 3) = 5x + 9$', mark: 'right' as const },
  { text: '$2x - 6 = 5x + 9$', mark: 'right' as const },
  { text: '$2x - 5x = 9 - 6$', mark: 'wrong' as const },
  { text: '$-3x = 3$', mark: 'carried' as const },
  { text: '$x = -1$', mark: 'carried' as const },
]

export function Landing() {
  const { t, language } = useLanguage()
  const enter = useEnter()
  const guest = useMutation({ mutationFn: () => api.tryAsGuest(language), onSuccess: enter })
  useTitle(undefined)
  const facts = [
    [t.factAlgebraTitle, t.factAlgebraBody],
    [t.factHintsTitle, t.factHintsBody],
    [t.factTeacherTitle, t.factTeacherBody],
  ]
  return (
    <>
      <section className="grid items-center gap-10 py-6 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:gap-16 lg:py-14">
        <div>
          <h1 className="text-[2.5rem] leading-[1.04] font-bold [font-stretch:88%] sm:text-6xl">{t.heroTitle}</h1>
          <p className="mt-5 max-w-[34rem] text-lg text-ink-2 sm:text-xl">{t.heroBody}</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button onClick={() => guest.mutate()} busy={guest.isPending}>
              {t.heroGuest}
            </Button>
            <Link to="/signup?role=student" className={buttonClass('secondary')}>
              {t.heroStudent}
            </Link>
            <Link to="/signup?role=teacher" className={buttonClass('secondary')}>
              {t.heroTeacher}
            </Link>
          </div>
          <ErrorNote error={guest.error} className="mt-4" />
          <p className="mt-5 text-ink-2">
            {t.heroHave}{' '}
            <Link to="/signin" className="font-semibold text-pen underline underline-offset-4">
              {t.signIn}
            </Link>
          </p>
        </div>
        <Sheet lines={DEMO} note={t.demoNote} animate label={t.yourWorking} />
      </section>
      <section className="mt-10 grid gap-x-10 gap-y-8 border-t border-line pt-10 sm:grid-cols-3">
        {facts.map(([title, body]) => (
          <div key={title}>
            <h2 className="text-xl">{title}</h2>
            <p className="mt-2 text-ink-2">{body}</p>
          </div>
        ))}
      </section>
    </>
  )
}
