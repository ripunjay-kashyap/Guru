import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, Camera, FolderPlus, LayoutDashboard, LogOut, Menu, Moon, PanelLeftClose, PanelLeftOpen, Sun, UserPlus, X } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'
import { Link, Outlet, ScrollRestoration, useLocation, useNavigate } from 'react-router'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { AUTH_HIDDEN, enterRoleSession, getSavedMode, useEnter, useMe } from '../lib/session'
import type { Role } from '../lib/types'
import { Button, buttonClass, Dialog, ErrorNote, Field, Segmented, Spinner } from './ui'

export function BrandMark({ className = 'size-8' }: { className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 32 32" className={`${className} shrink-0 rounded-xl bg-sheet shadow-[0_0_0_1px_var(--line)]`}>
      <path d="M9 0v32" className="stroke-margin" strokeWidth="1.5" />
      <path d="M12 17.500c2 1.400 3.400 3.200 4.600 5.800C18.600 16 21.800 11 27 7" fill="none" className="stroke-pen" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Wordmark() {
  return (
    <span className="flex items-center gap-2 text-lg font-bold tracking-tight">
      <BrandMark />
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
  const location = useLocation()
  const [joinOpen, setJoinOpen] = useState(false)
  const [createOpen, setCreateOpen] = useState(false)
  const [mobileMenu, setMobileMenu] = useState(false)
  const [collapsed, setCollapsed] = useState(false)

  const signOut = useMutation({
    mutationFn: api.signOut,
    onSuccess: () => {
      enter(null)
      void navigate('/')
    },
  })
  const switchMode = useMutation({
    mutationFn: (role: Role) => enterRoleSession(role, language),
    onSuccess: (user) => {
      enter(user)
      setMobileMenu(false)
      void navigate('/')
    },
  })

  const activeMode = me?.role ?? getSavedMode()
  const teacherClasses = useQuery({
    queryKey: ['classes'],
    queryFn: api.classes,
    enabled: false,
  })

  const isOverview = location.pathname === '/'
  const isNew = location.pathname === '/new'

  const sidebarItemClass = (active: boolean, isCollapsed: boolean) =>
    `pressable flex items-center rounded-full font-medium transition-colors ${
      isCollapsed ? 'mx-auto size-10 justify-center' : 'w-full gap-2.5 px-3.5 py-2 text-left text-[0.9375rem]'
    } ${active ? 'bg-fg text-on-fg' : 'text-ink-2 hover:bg-pen-wash hover:text-ink'}`

  const renderSidebar = (isCollapsed: boolean, isMobile = false) => (
    <div className="flex h-full flex-col overflow-y-auto px-3 py-4">
      <div className={`flex items-center ${isCollapsed ? 'justify-center' : 'justify-between gap-2 px-1.5'}`}>
        {!isCollapsed && (
          <Link to="/" onClick={() => setMobileMenu(false)} className="flex min-w-0 items-center gap-2.5 rounded-xl">
            <BrandMark className="size-8" />
            <div className="min-w-0">
              <p className="truncate text-[0.9375rem] font-semibold text-ink">
                Guru <span lang="hi" className="font-normal text-ink-3">गुरु</span>
              </p>
              <p className="truncate text-xs text-ink-3">{activeMode === 'teacher' ? t.workspaceTeacher : t.workspaceStudent}</p>
            </div>
          </Link>
        )}
        {isMobile ? (
          <button
            type="button"
            onClick={() => setMobileMenu(false)}
            aria-label={t.closeMenu}
            className="pressable grid size-8 place-items-center rounded-full text-ink-3 hover:bg-pen-wash hover:text-ink"
          >
            <X aria-hidden className="size-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={() => setCollapsed((now) => !now)}
            aria-label={isCollapsed ? t.expandSidebar : t.collapseSidebar}
            title={isCollapsed ? t.expandSidebar : t.collapseSidebar}
            className="pressable grid size-8 shrink-0 place-items-center rounded-full text-ink-3 hover:bg-pen-wash hover:text-ink"
          >
            {isCollapsed ? <PanelLeftOpen aria-hidden className="size-4" /> : <PanelLeftClose aria-hidden className="size-4" />}
          </button>
        )}
      </div>

      <nav aria-label={t.overview} className="mt-5 space-y-1">
        <Link
          to="/"
          onClick={() => setMobileMenu(false)}
          title={activeMode === 'teacher' ? t.classesNav : t.overview}
          aria-label={activeMode === 'teacher' ? t.classesNav : t.overview}
          className={sidebarItemClass(isOverview, isCollapsed)}
        >
          <LayoutDashboard aria-hidden className="size-4 shrink-0" />
          {!isCollapsed && <span>{activeMode === 'teacher' ? t.classesNav : t.overview}</span>}
        </Link>
        {activeMode === 'student' ? (
          <>
            <Link
              to="/new"
              onClick={() => setMobileMenu(false)}
              title={t.newProblem}
              aria-label={t.newProblem}
              className={sidebarItemClass(isNew, isCollapsed)}
            >
              <Camera aria-hidden className="size-4 shrink-0" />
              {!isCollapsed && <span>{t.newProblem}</span>}
            </Link>
            <button
              type="button"
              onClick={() => {
                setMobileMenu(false)
                setJoinOpen(true)
              }}
              title={t.joinClass}
              aria-label={t.joinClass}
              className={sidebarItemClass(joinOpen, isCollapsed)}
            >
              <UserPlus aria-hidden className="size-4 shrink-0" />
              {!isCollapsed && <span>{t.joinClass}</span>}
            </button>
          </>
        ) : (
          <button
            type="button"
            onClick={() => {
              setMobileMenu(false)
              setCreateOpen(true)
            }}
            title={t.createClass}
            aria-label={t.createClass}
            className={sidebarItemClass(createOpen, isCollapsed)}
          >
            <FolderPlus aria-hidden className="size-4 shrink-0" />
            {!isCollapsed && <span>{t.createClass}</span>}
          </button>
        )}
      </nav>

      {!isCollapsed && activeMode === 'student' && me && me.classes.length > 0 && (
        <div className="mt-6 border-t border-line pt-4">
          <p className="px-3 text-xs font-semibold tracking-wide text-ink-3 uppercase">{t.yourClasses}</p>
          <ul className="mt-2 space-y-1">
            {me.classes.map((item) => (
              <li key={item.id}>
                <Link
                  to="/"
                  onClick={() => setMobileMenu(false)}
                  className="flex items-center gap-2.5 rounded-full px-3 py-1.5 text-[0.875rem] text-ink-2 hover:bg-pen-wash hover:text-ink"
                >
                  <BookOpen aria-hidden className="size-3.5 shrink-0 text-ink-3" />
                  <span className="truncate">{item.name}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!isCollapsed && activeMode === 'teacher' && teacherClasses.data && teacherClasses.data.length > 0 && (
        <div className="mt-6 border-t border-line pt-4">
          <p className="px-3 text-xs font-semibold tracking-wide text-ink-3 uppercase">{t.classesNav}</p>
          <ul className="mt-2 space-y-1">
            {teacherClasses.data.map((item) => (
              <li key={item.id}>
                <Link
                  to={`/class/${item.id}`}
                  onClick={() => setMobileMenu(false)}
                  className={sidebarItemClass(location.pathname === `/class/${item.id}`, false)}
                >
                  <BookOpen aria-hidden className="size-3.5 shrink-0" />
                  <span className="truncate">{item.name}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-auto space-y-3 border-t border-line pt-4">
        {isCollapsed ? (
          <div className="flex flex-col items-center gap-2">
            {AUTH_HIDDEN && (
              <button
                type="button"
                disabled={switchMode.isPending}
                onClick={() => switchMode.mutate(activeMode === 'student' ? 'teacher' : 'student')}
                title={activeMode === 'student' ? t.teacher : t.student}
                aria-label={activeMode === 'student' ? t.teacher : t.student}
                className="pressable grid size-9 place-items-center rounded-full bg-fg text-xs font-semibold text-on-fg"
              >
                {activeMode === 'teacher' ? 'T' : 'S'}
              </button>
            )}
            <button
              type="button"
              onClick={() => setLanguage(language === 'en' ? 'hi' : 'en')}
              title={t.languageLabel}
              aria-label={t.languageLabel}
              className="pressable grid size-9 place-items-center rounded-full border border-line bg-sheet text-xs font-semibold text-ink"
            >
              {language === 'en' ? 'EN' : 'हिं'}
            </button>
            <ThemeToggle />
          </div>
        ) : (
          <>
            {AUTH_HIDDEN && (
              <Segmented
                label={t.modeLabel}
                value={activeMode}
                disabled={switchMode.isPending}
                onChange={(next) => {
                  if (next !== activeMode) switchMode.mutate(next)
                }}
                small
                className="flex w-full"
                options={[
                  { value: 'student', label: t.student },
                  { value: 'teacher', label: t.teacher },
                ]}
              />
            )}
            <div className="flex items-center justify-between gap-2">
              <Segmented
                label={t.languageLabel}
                value={language}
                onChange={setLanguage}
                small
                className="flex-1"
                options={[
                  { value: 'en', label: 'EN', lang: 'en' },
                  { value: 'hi', label: 'हिं', lang: 'hi' },
                ]}
              />
              <ThemeToggle />
            </div>
            <div className="flex items-center justify-between gap-2 rounded-2xl bg-sheet px-3 py-2 shadow-[0_0_0_1px_var(--line)]">
              <div className="flex min-w-0 items-center gap-2.5">
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-fg text-xs font-semibold text-on-fg">
                  {activeMode === 'teacher' ? 'T' : 'S'}
                </span>
                <div className="min-w-0">
                  <p className="truncate text-[0.875rem] font-semibold text-ink">{activeMode === 'teacher' ? t.teacher : t.student}</p>
                  <p className="truncate text-xs text-ink-3">{activeMode === 'teacher' ? t.workspaceTeacher : t.workspaceStudent}</p>
                </div>
              </div>
              {!AUTH_HIDDEN && me && (
                <button
                  type="button"
                  onClick={() => signOut.mutate()}
                  disabled={signOut.isPending}
                  title={t.signOut}
                  aria-label={t.signOut}
                  className="pressable grid size-8 shrink-0 place-items-center rounded-full text-ink-2 hover:bg-pen-wash hover:text-ink"
                >
                  {signOut.isPending ? <Spinner /> : <LogOut aria-hidden className="size-4" />}
                </button>
              )}
              {!AUTH_HIDDEN && me === null && (
                <Link to="/signin" onClick={() => setMobileMenu(false)} className={buttonClass('secondary', true)}>
                  {t.signIn}
                </Link>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )

  return (
    <div className="min-h-dvh w-full bg-page-bg text-text-primary">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-sheet focus:px-4 focus:py-2">
        {t.skipToContent}
      </a>

      <div className="flex min-h-dvh w-full">
        {/* Collapsible desktop sidebar */}
        <aside
          aria-label={t.appName}
          className={`sticky top-0 hidden h-dvh shrink-0 border-r border-line bg-header-bg transition-[width] duration-200 lg:block ${
            collapsed ? 'w-[4.5rem]' : 'w-64'
          }`}
        >
          {renderSidebar(collapsed)}
        </aside>

        {/* Mobile slide-over drawer */}
        {mobileMenu && (
          <div className="fixed inset-0 z-40 flex lg:hidden">
            <div className="fixed inset-0 bg-ink/25 backdrop-blur-[1px]" onClick={() => setMobileMenu(false)} aria-hidden />
            <aside aria-label={t.appName} className="relative z-10 h-full w-72 max-w-[85vw] border-r border-line bg-header-bg shadow-[var(--shadow-xs)]">
              {renderSidebar(false, true)}
            </aside>
          </div>
        )}

        <div className="flex min-w-0 flex-1 flex-col">
          {/* Compact mobile-only menu trigger (desktop header removed) */}
          <div className="sticky top-0 z-20 flex items-center justify-between gap-2 border-b border-line bg-header-bg/95 px-4 py-2.5 backdrop-blur-sm lg:hidden">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setMobileMenu(true)}
                aria-label={t.openMenu}
                className="pressable grid size-9 place-items-center rounded-full text-ink-2 hover:bg-pen-wash hover:text-ink"
              >
                <Menu aria-hidden className="size-5" />
              </button>
              <Link to="/" className="rounded-full">
                <Wordmark />
              </Link>
            </div>
            <div className="flex items-center gap-1.5">
              {activeMode === 'student' ? (
                <>
                  <Link to="/new" aria-label={t.newProblem} title={t.newProblem} className="pressable grid size-9 place-items-center rounded-full bg-fg text-on-fg">
                    <Camera aria-hidden className="size-4" />
                  </Link>
                  <button
                    type="button"
                    onClick={() => setJoinOpen(true)}
                    aria-label={t.joinClass}
                    title={t.joinClass}
                    className="pressable grid size-9 place-items-center rounded-full border border-line bg-sheet text-fg"
                  >
                    <UserPlus aria-hidden className="size-4" />
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => setCreateOpen(true)}
                  aria-label={t.createClass}
                  title={t.createClass}
                  className="pressable grid size-9 place-items-center rounded-full bg-fg text-on-fg"
                >
                  <FolderPlus aria-hidden className="size-4" />
                </button>
              )}
            </div>
          </div>

          <main id="main" className="w-full flex-1 px-4 pt-6 pb-16 sm:px-6 lg:px-8 lg:pt-8">
            {switchMode.error && <ErrorNote error={switchMode.error} className="mb-4" />}
            <Outlet />
          </main>
        </div>
      </div>

      <JoinClassDialog open={joinOpen} onClose={() => setJoinOpen(false)} />
      <CreateClassDialog open={createOpen} onClose={() => setCreateOpen(false)} />
      <ScrollRestoration />
    </div>
  )
}

function JoinClassDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useLanguage()
  const enter = useEnter()
  const [code, setCode] = useState('')
  const join = useMutation({
    mutationFn: api.joinClass,
    onSuccess: (next) => {
      enter(next)
      setCode('')
      onClose()
    },
  })
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (code.trim()) join.mutate(code)
  }
  return (
    <Dialog open={open} onClose={onClose} title={t.joinClass}>
      <form onSubmit={submit}>
        <Field
          label={t.classCode}
          value={code}
          onChange={(event) => setCode(event.target.value.toUpperCase())}
          maxLength={12}
          autoComplete="off"
          spellCheck={false}
          autoFocus
        />
        <p className="mt-2 text-[0.9375rem] text-ink-3">{t.joinPrivacy}</p>
        <ErrorNote error={join.error} className="mt-3" />
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t.cancel}
          </Button>
          <Button type="submit" busy={join.isPending} disabled={!code.trim()}>
            {t.join}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

function CreateClassDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useLanguage()
  const client = useQueryClient()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const create = useMutation({
    mutationFn: api.createClass,
    onSuccess: (item) => {
      void client.invalidateQueries({ queryKey: ['classes'] })
      setName('')
      onClose()
      void navigate(`/class/${item.id}`)
    },
  })
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (name.trim()) create.mutate(name)
  }
  return (
    <Dialog open={open} onClose={onClose} title={t.createClass}>
      <form onSubmit={submit}>
        <Field label={t.className} value={name} onChange={(event) => setName(event.target.value)} placeholder={t.classNamePlaceholder} maxLength={80} autoFocus />
        <ErrorNote error={create.error} className="mt-3" />
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t.cancel}
          </Button>
          <Button type="submit" busy={create.isPending} disabled={!name.trim()}>
            {t.create}
          </Button>
        </div>
      </form>
    </Dialog>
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
    <button type="button" onClick={toggle} aria-label={label} title={label} className="pressable grid size-9 shrink-0 place-items-center rounded-full border border-line bg-sheet text-ink-2 hover:bg-pen-wash hover:text-ink">
      {dark ? <Sun aria-hidden className="size-4" /> : <Moon aria-hidden className="size-4" />}
    </button>
  )
}
