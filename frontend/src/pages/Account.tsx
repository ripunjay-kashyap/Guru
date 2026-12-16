import { useMutation } from '@tanstack/react-query'
import { Eye, EyeOff } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'
import { Button, ErrorNote, Field, Segmented } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useEnter, useMe, useTitle } from '../lib/session'
import type { Role } from '../lib/types'

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/** Only paths on this site: a link must not be able to send someone elsewhere after they sign in. */
const safeNext = (next: string | null) => (next && /^\/(?![/\\])/.test(next) ? next : '/')

function PasswordField(props: { value: string; onChange: (value: string) => void; hint?: string; error?: string; isNew?: boolean }) {
  const { t } = useLanguage()
  const [visible, setVisible] = useState(false)
  const label = visible ? t.hidePassword : t.showPassword
  return (
    <Field
      label={t.password}
      type={visible ? 'text' : 'password'}
      autoComplete={props.isNew ? 'new-password' : 'current-password'}
      value={props.value}
      onChange={(event) => props.onChange(event.target.value)}
      hint={props.hint}
      error={props.error}
      required
      maxLength={128}
      trailing={
        <button type="button" onClick={() => setVisible(!visible)} aria-label={label} title={label} className="pressable grid size-9 place-items-center rounded-md text-ink-3 hover:text-ink">
          {visible ? <EyeOff aria-hidden className="size-5" /> : <Eye aria-hidden className="size-5" />}
        </button>
      }
    />
  )
}

export function SignIn() {
  const { t } = useLanguage()
  useTitle(t.signIn)
  const { data: me } = useMe()
  const enter = useEnter()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const signIn = useMutation({
    mutationFn: api.signIn,
    onSuccess: (user) => {
      enter(user)
      void navigate(next, { replace: true })
    },
  })
  if (me && !signIn.isSuccess) return <Navigate to={next} replace />

  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    signIn.mutate({ email, password })
  }
  return (
    <div className="mx-auto max-w-md pt-6">
      <h1 className="text-3xl">{t.signInTitle}</h1>
      <form onSubmit={submit} className="mt-7 space-y-5">
        <Field label={t.email} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <PasswordField value={password} onChange={setPassword} />
        <ErrorNote error={signIn.error} />
        <Button type="submit" busy={signIn.isPending} className="w-full">
          {t.signIn}
        </Button>
      </form>
      <p className="mt-6 text-ink-2">
        {t.noAccount}{' '}
        <Link to={next.startsWith('/join/') ? `/signup?role=student&code=${next.slice(6)}` : '/signup'} className="font-semibold text-pen underline underline-offset-4">
          {t.signUp}
        </Link>
      </p>
    </div>
  )
}

export function SignUp() {
  const { t, language } = useLanguage()
  useTitle(t.signUp)
  const { data: me } = useMe()
  const enter = useEnter()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const invite = params.get('code')?.toUpperCase() ?? ''
  const [role, setRole] = useState<Role>(params.get('role') === 'teacher' && !invite ? 'teacher' : 'student')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState(invite)
  const [tried, setTried] = useState(false)
  const signUp = useMutation({
    mutationFn: api.signUp,
    onSuccess: (user) => {
      enter(user)
      void navigate('/', { replace: true })
    },
  })
  if (me && !signUp.isSuccess) return <Navigate to={invite ? `/join/${invite}` : '/'} replace />

  const failure = signUp.error instanceof ApiError ? signUp.error.code : null
  const errors = {
    name: tried && !name.trim() ? t.errors.invalid_name : undefined,
    email: tried && !EMAIL.test(email.trim()) ? t.errors.invalid_email : failure === 'email_taken' ? t.errors.email_taken : undefined,
    password: tried && password.length < 8 ? t.errors.invalid_password : undefined,
    code: failure === 'unknown_code' ? t.errors.unknown_code : undefined,
  }
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    setTried(true)
    if (!name.trim() || !EMAIL.test(email.trim()) || password.length < 8) return
    signUp.mutate({ name, email, password, role, language, ...(role === 'student' && code.trim() && { join_code: code }) })
  }
  return (
    <div className="mx-auto max-w-md pt-6">
      <h1 className="text-3xl">{invite ? t.signUpForClass : t.signUpTitle}</h1>
      <form onSubmit={submit} noValidate className="mt-7 space-y-5">
        {!invite && (
          <div>
            <p className="mb-1.5 text-[0.9375rem] font-semibold">{t.iAmA}</p>
            <Segmented
              label={t.iAmA}
              value={role}
              onChange={setRole}
              className="flex"
              options={[
                { value: 'student', label: t.student },
                { value: 'teacher', label: t.teacher },
              ]}
            />
          </div>
        )}
        <Field label={t.name} autoComplete="name" required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
        <Field label={t.email} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} />
        <PasswordField value={password} onChange={setPassword} hint={t.passwordHint} error={errors.password} isNew />
        {role === 'student' && (
          <Field
            label={t.classCode}
            value={code}
            maxLength={12}
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            hint={code ? t.joinPrivacy : t.classCodeHint}
            error={errors.code}
          />
        )}
        {signUp.error && failure !== 'email_taken' && failure !== 'unknown_code' && <ErrorNote error={signUp.error} />}
        <Button type="submit" busy={signUp.isPending} className="w-full">
          {t.signUp}
        </Button>
      </form>
      <p className="mt-6 text-ink-2">
        {t.heroHave}{' '}
        <Link to={invite ? `/signin?next=/join/${invite}` : '/signin'} className="font-semibold text-pen underline underline-offset-4">
          {t.signIn}
        </Link>
      </p>
    </div>
  )
}
