import { LogOut, Moon, Sun } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, Outlet, ScrollRestoration, useNavigate } from 'react-router'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useEnter, useMe } from '../lib/session'
import type { Me } from '../lib/types'
import { Button, buttonClass, ErrorNote, Segmented, Spinner } from './ui'

export function Wordmark() {
  return (
    <span className="flex items-center gap-2 text-xl font-bold tracking-tight">
      <svg aria-hidden viewBox="0 0 32 32" className="size-8 rounded-[7px] bg-sheet shadow-[0_0_0_1px_var(--line)]">
        <path d="M9 0v32" className="stroke-margin" strokeWidth="1.5" />
        <path d="M12 17.500c2 1.400 3.400 3.200 4.600 5.800C18.600 16 21.800 11 27 7" fill="none" className="stroke-red" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span>
        Guru <span lang="hi" className="font-medium text-ink-3">गुरु</span>
      </span>
    </span>
  )
}

export function Shell() {
  const { t, language, setLanguage } = useLanguage()
  const { data: me } = useMe()
  const enter = useEnter()
  const navigate = useNavigate()
  const signOut = useMutation({
    mutationFn: api.signOut,
    onSuccess: () => {
      enter(null)
      void navigate('/')
    },
  })

  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-20 focus:rounded-lg focus:bg-sheet focus:px-4 focus:py-2">
        {t.skipToContent}
      </a>
      <header className="mx-auto flex w-full max-w-6xl items-center gap-2 px-4 py-4 sm:gap-3 sm:px-6">
        <Link to="/" aria-label={t.appName} className="mr-auto rounded-lg">
          <Wordmark />
        </Link>
        <Segmented
          label={t.languageLabel}
          value={language}
          onChange={setLanguage}
          small
          options={[
            { value: 'en', label: 'EN', lang: 'en' },
            { value: 'hi', label: 'हिं', lang: 'hi' },
          ]}
        />
        <ThemeToggle />
        {me && (
          <button
            type="button"
            onClick={() => signOut.mutate()}
            disabled={signOut.isPending}
            title={`${t.signOut} (${me.name})`}
            className="pressable flex h-9 items-center gap-2 rounded-lg px-2 text-[0.9375rem] font-medium text-ink-2 hover:bg-pen-wash hover:text-ink sm:px-3"
          >
            {signOut.isPending ? <Spinner /> : <LogOut aria-hidden className="size-4" />}
            <span className="max-sm:sr-only">{t.signOut}</span>
          </button>
        )}
        {me === null && (
          <Link to="/signin" className={buttonClass('secondary', true)}>
            {t.signIn}
          </Link>
        )}
      </header>
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 pt-4 pb-20 sm:px-6 sm:pt-6">
        {me?.guest && <GuestBar me={me} />}
        <Outlet />
      </main>
      <ScrollRestoration />
    </div>
  )
}

/** A guest is one person with two accounts, so that they can see their own mistake arrive on the teacher's side. */
function GuestBar({ me }: { me: Me }) {
  const { t } = useLanguage()
  const enter = useEnter()
  const navigate = useNavigate()
  const change = useMutation({
    mutationFn: async () => {
      const next = await api.switchSides()
      const [first] = next.role === 'teacher' ? await api.classes() : []
      return { next, path: first ? `/class/${first.id}` : '/' }
    },
    onSuccess: async ({ next, path }) => {
      // Home suits both sides. The page that is open now belongs to only one of them.
      await navigate('/')
      enter(next)
      if (path !== '/') window.setTimeout(() => void navigate(path))
    },
  })
  const isStudent = me.role === 'student'
  return (
    <div className="mb-7">
      <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 rounded-xl bg-pen-wash px-4 py-2.5">
        <p className="text-[0.9375rem]">{isStudent ? t.guestStudent : t.guestTeacher}</p>
        <Button variant="secondary" small onClick={() => change.mutate()} busy={change.isPending}>
          {isStudent ? t.seeTeacher : t.seeStudent}
        </Button>
      </div>
      <ErrorNote error={change.error} className="mt-3" />
    </div>
  )
}

function ThemeToggle() {
  const { t } = useLanguage()
  const [dark, setDark] = useState(document.documentElement.dataset.theme === 'dark')
  const toggle = () => {
    const next = dark ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try {
      localStorage.setItem('guru-theme', next)
    } catch {
      // The choice still applies to this visit.
    }
    setDark(!dark)
  }
  const label = dark ? t.switchToLight : t.switchToDark
  return (
    <button type="button" onClick={toggle} aria-label={label} title={label} className="pressable grid size-9 place-items-center rounded-lg text-ink-2 hover:bg-pen-wash hover:text-ink">
      {dark ? <Sun aria-hidden className="size-5" /> : <Moon aria-hidden className="size-5" />}
    </button>
  )
}
