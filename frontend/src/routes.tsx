import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, useLocation, type RouteObject } from 'react-router'
import { Shell } from './components/Shell'
import { LoadFailure, Loading, Skeleton } from './components/ui'
import { AUTH_HIDDEN, getSavedMode, useAutoEnterRole, useMe } from './lib/session'
import type { Role } from './lib/types'
import { SignIn, SignUp } from './pages/Account'
import { Join } from './pages/Join'
import { Landing } from './pages/Landing'
import { Crash, NotFound } from './pages/Problems'

// Landing and account pages load at once. Each side of the app then loads only its own code.
const StudentHomePage = lazy(() => import('./pages/StudentHome').then((page) => ({ default: page.StudentHomePage })))
const NewProblem = lazy(() => import('./pages/NewProblem').then((page) => ({ default: page.NewProblem })))
const ClassroomPage = lazy(() => import('./pages/Classroom').then((page) => ({ default: page.ClassroomPage })))
const DoubtPreviewPage = lazy(() => import('./pages/DoubtPreview').then((page) => ({ default: page.DoubtPreviewPage })))
const WorksheetPage = lazy(() => import('./pages/Worksheet').then((page) => ({ default: page.WorksheetPage })))
const TeacherHome = lazy(() => import('./pages/TeacherHome').then((page) => ({ default: page.TeacherHome })))
const ClassPage = lazy(() => import('./pages/ClassPage').then((page) => ({ default: page.ClassPage })))

function Start() {
  const { data: me, error, refetch } = useMe()
  const auto = useAutoEnterRole(getSavedMode(), AUTH_HIDDEN && me === null)
  if (error) return <LoadFailure error={error} retry={() => void refetch()} />
  if (auto.error) return <LoadFailure error={auto.error} retry={auto.retry} />
  if (me === undefined || (AUTH_HIDDEN && me === null)) return <PageSkeleton />
  if (me === null) return <Landing />
  return <Suspense fallback={<PageSkeleton />}>{me.role === 'teacher' ? <TeacherHome /> : <StudentHomePage me={me} />}</Suspense>
}

function Only({ role, children }: { role: Role; children: ReactNode }) {
  const { data: me, error, refetch } = useMe()
  const auto = useAutoEnterRole(role, AUTH_HIDDEN && me === null)
  const location = useLocation()
  if (error) return <LoadFailure error={error} retry={() => void refetch()} />
  if (auto.error) return <LoadFailure error={auto.error} retry={auto.retry} />
  if (me === undefined || (AUTH_HIDDEN && me === null)) return <PageSkeleton />
  if (me === null) return <Navigate to={`/signin?next=${encodeURIComponent(location.pathname)}`} replace />
  if (me.role !== role) return <Navigate to="/" replace />
  return <Suspense fallback={<PageSkeleton />}>{children}</Suspense>
}

function PageSkeleton() {
  return (
    <Loading>
      <Skeleton className="h-10 w-64" />
      <Skeleton className="mt-8 h-40 w-full" />
      <Skeleton className="mt-4 h-40 w-full" />
    </Loading>
  )
}

export const routes: RouteObject[] = [
  {
    element: <Shell />,
    errorElement: <Crash />,
    children: [
      { index: true, element: <Start /> },
      { path: 'signin', element: AUTH_HIDDEN ? <Navigate to="/" replace /> : <SignIn /> },
      { path: 'signup', element: AUTH_HIDDEN ? <Navigate to="/" replace /> : <SignUp /> },
      { path: 'join/:code', element: <Join /> },
      { path: 'new', element: <Only role="student"><NewProblem /></Only> },
      { path: 'classroom/:id', element: <Only role="student"><ClassroomPage /></Only> },
      { path: 'preview', element: <Only role="student"><DoubtPreviewPage /></Only> },
      { path: 'p/:id', element: <Only role="student"><WorksheetPage /></Only> },
      { path: 'class/:id', element: <Only role="teacher"><ClassPage /></Only> },
      { path: '*', element: <NotFound /> },
    ],
  },
]
