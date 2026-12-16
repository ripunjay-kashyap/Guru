import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowLeftRight, Camera, FolderPlus, LayoutDashboard, LogOut, Menu, Moon, PanelLeftClose, PanelLeftOpen, Sun, UserPlus, X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, Outlet, ScrollRestoration, useLocation, useNavigate } from 'react-router'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useEnter, useMe } from '../lib/session'
import type { Me } from '../lib/types'
import { CreateClassDialog, JoinClassDialog } from './ClassDialogs'
import { Avatar, bannerClass, initials } from './dashboard'
import { Button, buttonClass, ErrorNote, Segmented, Spinner } from './ui'

export function Wordmark() {
  return (
    <span className="flex items-center gap-2 text-xl font-bold tracking-tight">
      <svg aria-hidden viewBox="0 0 32 32" className="brand-mark size-8 shrink-0 rounded-[8px] bg-white shadow-[0_0_0_1px_var(--line)]">
        <path d="M9 0v32" stroke="#f0a3ad" strokeWidth="1.5" />
        <path d="M12 17.500c2 1.400 3.400 3.200 4.600 5.800C18.600 16 21.800 11 27 7" fill="none" stroke="#d70015" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span>
        Guru <span lang="hi" className="font-medium text-ink-3">गुरु</span>
      </span>
    </span>
  )
}

/** Below this width the whiteboard needs the room more than the sidebar does. */
const WIDE = 1280

export function Shell() {
  const { t } = useLanguage()
  const { data: me } = useMe()
  const { pathname } = useLocation()
  const [chosen, setChosen] = useState<boolean | null>(null)
  const [drawer, setDrawer] = useState(false)
  const [dialog, setDialog] = useState<'join' | 'create' | null>(null)
  const change = useSwitchSides()
  const narrow = chosen ?? (pathname.startsWith('/p/') && window.innerWidth < WIDE)
  const open = (next: 'join' | 'create') => {
    setDrawer(false)
    setDialog(next)
  }
  const shared = me ? { me, change, onDialog: open } : null

  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-sheet focus:px-4 focus:py-2">
        {t.skipToContent}
      </a>
      {/* Keeping <Outlet /> in one slot ensures auth changes never unmount the open page before navigation settles. */}
      <div className={me ? 'flex min-h-dvh' : 'flex min-h-dvh flex-col'}>
        {shared && (
          <aside aria-label={t.menu} className={`sticky top-0 hidden h-dvh shrink-0 border-r border-line lg:block ${narrow ? 'w-[4.5rem]' : 'w-64'}`}>
            <Sidebar
              {...shared}
              narrow={narrow}
              corner={
                <IconButton label={narrow ? t.expandSidebar : t.collapseSidebar} onClick={() => setChosen(!narrow)}>
                  {narrow ? <PanelLeftOpen aria-hidden className="size-4" /> : <PanelLeftClose aria-hidden className="size-4" />}
                </IconButton>
              }
            />
          </aside>
        )}
        {shared && (
          <Drawer open={drawer} onClose={() => setDrawer(false)}>
            <Sidebar
              {...shared}
              onFollow={() => setDrawer(false)}
              corner={
                <IconButton label={t.closeMenu} onClick={() => setDrawer(false)}>
                  <X aria-hidden className="size-4" />
                </IconButton>
              }
            />
          </Drawer>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          {me ? (
            <div className="sticky top-0 z-20 flex items-center gap-2 border-b border-line bg-desk/95 px-3 py-2 backdrop-blur-sm lg:hidden">
              <IconButton label={t.openMenu} onClick={() => setDrawer(true)}>
                <Menu aria-hidden className="size-5" />
              </IconButton>
              <Link to="/" aria-label={t.appName} className="mr-auto rounded-full">
                <Wordmark />
              </Link>
              {me.role === 'student' && (
                <Link to="/new" aria-label={t.newProblem} title={t.newProblem} className="pressable grid size-10 place-items-center rounded-full bg-pen text-on-pen">
                  <Camera aria-hidden className="size-4" />
                </Link>
              )}
            </div>
          ) : (
            <header className="mx-auto flex w-full max-w-6xl items-center gap-2 px-4 py-4 sm:gap-3 sm:px-6">
              <Link to="/" aria-label={t.appName} className="mr-auto rounded-full">
                <Wordmark />
              </Link>
              <LanguageSwitch />
              <ThemeToggle />
              {me === null && (
                <Link to="/signin" className={buttonClass('secondary', true)}>
                  {t.signIn}
                </Link>
              )}
            </header>
          )}
          <main
            id="main"
            className={
              me
                ? 'mx-auto w-full max-w-[84rem] flex-1 px-4 pt-5 pb-16 sm:px-6 lg:px-8 lg:pt-7'
                : 'mx-auto w-full max-w-6xl flex-1 px-4 pt-4 pb-20 sm:px-6 sm:pt-6'
            }
          >
            <div className="@container/main">
              {me?.guest && pathname === '/' && <GuestNote me={me} change={change} />}
              {me && <ErrorNote error={change.error} className="mb-5" />}
              <Outlet />
            </div>
          </main>
        </div>
        {me && <JoinClassDialog open={dialog === 'join'} onClose={() => setDialog(null)} />}
        {me && <CreateClassDialog open={dialog === 'create'} onClose={() => setDialog(null)} />}
      </div>
      <ScrollRestoration />
    </>
  )
}

type Change = ReturnType<typeof useSwitchSides>

/** A guest is one person with two accounts, so that they can see their own mistake arrive on the teacher's side. */
function useSwitchSides() {
  const enter = useEnter()
  const navigate = useNavigate()
  return useMutation({
    mutationFn: api.switchSides,
    onSuccess: async (next) => {
      // Home suits both sides. The page that is open now belongs to only one of them.
      await navigate('/')
      enter(next)
    },
  })
}

function GuestNote({ me, change }: { me: Me; change: Change }) {
  const { t } = useLanguage()
  const isStudent = me.role === 'student'
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-x-5 gap-y-2 rounded-[1.625rem] bg-pen-wash py-2 pr-2 pl-5">
      <p className="text-[0.9375rem]">{isStudent ? t.guestStudent : t.guestTeacher}</p>
      <Button variant="secondary" small onClick={() => change.mutate()} busy={change.isPending}>
        {isStudent ? t.seeTeacher : t.seeStudent}
      </Button>
    </div>
  )
}

interface SidebarProps {
  me: Me
  change: Change
  corner: ReactNode
  narrow?: boolean
  onDialog: (dialog: 'join' | 'create') => void
  onFollow?: () => void
}

function Sidebar({ me, change, corner, narrow = false, onDialog, onFollow }: SidebarProps) {
  const { t } = useLanguage()
  const { pathname } = useLocation()
  const enter = useEnter()
  const navigate = useNavigate()
  const isTeacher = me.role === 'teacher'
  const taught = useQuery({ queryKey: ['classes'], queryFn: api.classes, enabled: isTeacher, staleTime: 0 })
  const sidebarClasses = isTeacher
    ? (taught.data ?? []).map((one) => ({ id: one.id, name: one.name, subtitle: one.join_code, badge: initials(one.name) }))
    : me.classes.map((one) => ({ id: one.id, name: one.name, subtitle: one.teacher, badge: initials(one.teacher) }))
  const signOut = useMutation({
    mutationFn: api.signOut,
    onSuccess: () => {
      enter(null)
      void navigate('/')
    },
  })
  const item = { narrow, onFollow }
  return (
    <div className="flex h-full flex-col overflow-y-auto px-3 py-4">
      <div className={`flex items-center ${narrow ? 'justify-center' : 'justify-between gap-2 pl-1.5'}`}>
        {!narrow && (
          <Link to="/" onClick={onFollow} aria-label={t.appName} className="rounded-full">
            <Wordmark />
          </Link>
        )}
        {corner}
      </div>
      <nav aria-label={t.menu} className="mt-5 space-y-1">
        <Item {...item} to="/" icon={<LayoutDashboard aria-hidden />} label={t.dashboard} />
        {isTeacher ? (
          <Item {...item} onPress={() => onDialog('create')} icon={<FolderPlus aria-hidden />} label={t.createClass} />
        ) : (
          <>
            <Item {...item} to="/new" icon={<Camera aria-hidden />} label={t.newProblem} />
            <Item {...item} onPress={() => onDialog('join')} icon={<UserPlus aria-hidden />} label={t.joinClass} />
          </>
        )}
      </nav>
      {sidebarClasses.length > 0 &&
        (narrow ? (
          <div className="mt-4 flex flex-col items-center gap-2 border-t border-line pt-3">
            {sidebarClasses.map((one, idx) => {
              const to = `/class/${one.id}`
              const active = pathname === to
              return (
                <Link
                  key={one.id}
                  to={to}
                  onClick={onFollow}
                  title={one.name}
                  aria-label={one.name}
                  aria-current={active ? 'page' : undefined}
                  className={`pressable grid size-9 shrink-0 place-items-center rounded-full text-xs font-semibold shadow-xs transition-transform hover:scale-105 ${bannerClass(idx)} ${active ? 'ring-2 ring-pen ring-offset-2 ring-offset-desk' : ''}`}
                >
                  {one.badge}
                </Link>
              )
            })}
          </div>
        ) : (
          <div className="mt-5 border-t border-line pt-4">
            <p className="mb-2.5 px-2 text-xs font-semibold tracking-wide text-ink-3 uppercase">{t.yourClasses}</p>
            <ul className="space-y-2">
              {sidebarClasses.map((one, idx) => {
                const to = `/class/${one.id}`
                const active = pathname === to
                return (
                  <li key={one.id}>
                    <Link
                      to={to}
                      onClick={onFollow}
                      aria-current={active ? 'page' : undefined}
                      className={`pressable relative flex items-center gap-2.5 overflow-hidden rounded-2xl p-2.5 shadow-xs transition-transform hover:scale-[1.01] ${bannerClass(idx)} ${active ? 'ring-2 ring-pen ring-offset-2 ring-offset-desk' : ''}`}
                    >
                      <span aria-hidden className="pointer-events-none absolute -top-6 -right-6 size-16 rounded-full bg-white/10" />
                      <span aria-hidden className="relative grid size-8 shrink-0 place-items-center rounded-full bg-black/35 text-[0.6875rem] font-semibold text-white ring-1 ring-white/50">
                        {one.badge}
                      </span>
                      <span className="relative min-w-0">
                        <span className="block truncate text-[0.8125rem] leading-tight font-semibold text-white">{one.name}</span>
                        <span className="block truncate text-[0.6875rem] text-white/80">{one.subtitle}</span>
                      </span>
                    </Link>
                  </li>
                )
              })}
            </ul>
          </div>
        ))}
      <div className={`mt-auto space-y-3 pt-6 ${narrow ? 'flex flex-col items-center' : ''}`}>
        {me.guest && narrow && (
          <IconButton label={isTeacher ? t.seeStudent : t.seeTeacher} onClick={() => change.mutate()}>
            {change.isPending ? <Spinner /> : <ArrowLeftRight aria-hidden className="size-4" />}
          </IconButton>
        )}
        {me.guest && !narrow && (
          <Segmented
            label={t.viewAs}
            value={me.role}
            onChange={() => !change.isPending && change.mutate()}
            small
            className="flex"
            options={[
              { value: 'student', label: t.student },
              { value: 'teacher', label: t.teacher },
            ]}
          />
        )}
        <div className={`flex items-center gap-2 ${narrow ? 'flex-col' : ''}`}>
          {narrow ? <CompactLanguageToggle /> : <LanguageSwitch className="flex flex-1" />}
          <ThemeToggle />
        </div>
        <div className={narrow ? '' : 'flex items-center gap-2.5 rounded-2xl border border-line bg-sheet py-2 pr-2 pl-3'}>
          {!narrow && (
            <>
              <Avatar name={me.name} className="size-8 text-xs" />
              <p className="min-w-0 flex-1 leading-tight">
                <span className="block truncate text-[0.9375rem] font-semibold">{me.name}</span>
                <span className="block text-sm text-ink-3">{isTeacher ? t.teacher : t.student}</span>
              </p>
            </>
          )}
          <IconButton label={`${t.signOut} (${me.name})`} onClick={() => signOut.mutate()} disabled={signOut.isPending}>
            {signOut.isPending ? <Spinner /> : <LogOut aria-hidden className="size-4" />}
          </IconButton>
        </div>
      </div>
    </div>
  )
}

interface ItemProps {
  icon: ReactNode
  label: string
  narrow: boolean
  to?: string
  onPress?: () => void
  onFollow?: () => void
}

function Item({ icon, label, narrow, to, onPress, onFollow }: ItemProps) {
  const { pathname } = useLocation()
  const active = to === pathname
  const shape = narrow ? 'mx-auto size-10 justify-center' : 'h-10 w-full gap-2.5 px-3.5 text-left text-[0.9375rem]'
  const className = `pressable flex items-center rounded-full font-medium [&>svg]:size-4 [&>svg]:shrink-0 ${shape} ${active ? 'bg-pen text-on-pen' : 'text-ink-2 hover:bg-pen-wash hover:text-ink'}`
  const content = (
    <>
      {icon}
      <span className={narrow ? 'sr-only' : 'truncate'}>{label}</span>
    </>
  )
  return to ? (
    <Link to={to} onClick={onFollow} title={label} aria-current={active ? 'page' : undefined} className={className}>
      {content}
    </Link>
  ) : (
    <button type="button" onClick={onPress} title={label} className={className}>
      {content}
    </button>
  )
}

function Drawer({ open, onClose, children }: { open: boolean; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  const { t } = useLanguage()
  useEffect(() => {
    if (open && !ref.current?.open) ref.current?.showModal()
    if (!open && ref.current?.open) ref.current.close()
  }, [open])
  return (
    <dialog
      ref={ref}
      aria-label={t.menu}
      onClose={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
      className="m-0 h-dvh max-h-none w-72 max-w-[85vw] border-r border-line bg-desk p-0 text-ink transition-transform duration-200 ease-out starting:open:-translate-x-full"
    >
      {open && children}
    </dialog>
  )
}

function IconButton({ label, onClick, disabled, children }: { label: string; onClick: () => void; disabled?: boolean; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      title={label}
      className="pressable grid size-9 shrink-0 place-items-center rounded-full text-ink-2 hover:bg-pen-wash hover:text-ink"
    >
      {children}
    </button>
  )
}

function LanguageSwitch({ className }: { className?: string }) {
  const { t, language, setLanguage } = useLanguage()
  return (
    <Segmented
      label={t.languageLabel}
      value={language}
      onChange={setLanguage}
      small
      className={className}
      options={[
        { value: 'en', label: 'EN', lang: 'en' },
        { value: 'hi', label: 'हिं', lang: 'hi' },
      ]}
    />
  )
}

function CompactLanguageToggle() {
  const { t, language, setLanguage } = useLanguage()
  const next = language === 'en' ? 'hi' : 'en'
  const nextLabel = next === 'hi' ? 'हिं' : 'EN'
  return (
    <IconButton label={`${t.languageLabel}: ${nextLabel}`} onClick={() => setLanguage(next)}>
      <span lang={next} className="text-xs font-semibold">
        {nextLabel}
      </span>
    </IconButton>
  )
}

function ThemeToggle() {
  const { t } = useLanguage()
  const [dark, setDark] = useState(document.documentElement.dataset.theme === 'dark')
  const toggle = () => {
    const next = dark ? 'light' : 'dark'
    const root = document.documentElement
    root.classList.add('theme-switching')
    root.dataset.theme = next
    window.setTimeout(() => root.classList.remove('theme-switching'), 380)
    try {
      localStorage.setItem('guru-theme', next)
    } catch {
      // The choice still applies to this visit.
    }
    setDark(!dark)
  }
  const label = dark ? t.switchToLight : t.switchToDark
  return (
    <IconButton label={label} onClick={toggle}>
      {dark ? <Sun aria-hidden className="size-4" /> : <Moon aria-hidden className="size-4" />}
    </IconButton>
  )
}
