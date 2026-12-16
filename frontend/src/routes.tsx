import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, useLocation, type RouteObject } from 'react-router'
import { Shell } from './components/Shell'
import { LoadFailure, Loading, Skeleton } from './components/ui'
import { useMe } from './lib/session'
import type { Me, Role } from './lib/types'
import { SignIn, SignUp } from './pages/Account'
import { Join } from './pages/Join'
import { Landing } from './pages/Landing'
import { Crash, NotFound } from './pages/Problems'

// Landing and account pages load at once. Each side of the app then loads only its own code.
const StudentHomePage = lazy(() => import('./pages/StudentHome').then((page) => ({ default: page.StudentHomePage })))
const NewProblem = lazy(() => import('./pages/NewProblem').then((page) => ({ default: page.NewProblem })))
const WorksheetPage = lazy(() => import('./pages/Worksheet').then((page) => ({ default: page.WorksheetPage })))
const StudentClass = lazy(() => import('./pages/StudentClass').then((page) => ({ default: page.StudentClass })))
const TeacherHome = lazy(() => import('./pages/TeacherHome').then((page) => ({ default: page.TeacherHome })))
const ClassPage = lazy(() => import('./pages/ClassPage').then((page) => ({ default: page.ClassPage })))

function Start() {
  const { data: me, error, refetch } = useMe()
  if (error) return <LoadFailure error={error} retry={() => void refetch()} />
  if (me === undefined) return <PageSkeleton />
  if (me === null) return <Landing />
  return <Suspense fallback={<PageSkeleton />}>{me.role === 'teacher' ? <TeacherHome me={me} /> : <StudentHomePage me={me} />}</Suspense>
}

/** For signed-in people, and for one side of the app when `role` is given. */
function Only({ role, children }: { role?: Role; children: ReactNode | ((me: Me) => ReactNode) }) {
  const { data: me, error, refetch } = useMe()
  const location = useLocation()
  if (error) return <LoadFailure error={error} retry={() => void refetch()} />
  if (me === undefined) return <PageSkeleton />
  if (me === null) return <Navigate to={`/signin?next=${encodeURIComponent(location.pathname)}`} replace />
  if (role && me.role !== role) return <Navigate to="/" replace />
  return <Suspense fallback={<PageSkeleton />}>{typeof children === 'function' ? children(me) : children}</Suspense>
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
      { path: 'signin', element: <SignIn /> },
      { path: 'signup', element: <SignUp /> },
      { path: 'join/:code', element: <Join /> },
      { path: 'new', element: <Only role="student"><NewProblem /></Only> },
      { path: 'p/:id', element: <Only role="student"><WorksheetPage /></Only> },
      { path: 'class/:id', element: <Only>{(me) => (me.role === 'teacher' ? <ClassPage /> : <StudentClass me={me} />)}</Only> },
      { path: '*', element: <NotFound /> },
    ],
  },
]
