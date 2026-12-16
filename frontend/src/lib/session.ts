import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useContext, useEffect, useState, type Dispatch, type SetStateAction } from 'react'
import { api, ApiError } from './api'
import { useLanguage } from './language'
import type { Language, Me, Role } from './types'

/** Set to false to re-enable the sign-in and sign-up flow. */
export const AUTH_HIDDEN: boolean = true

const MODE_STORAGE_KEY = 'guru-mode'

const DEMO_ACCOUNTS: Record<Role, { name: string; email: string; password: string }> = {
  student: { name: 'Student', email: 'student@guru.local', password: 'guru-student-mode' },
  teacher: { name: 'Teacher', email: 'teacher@guru.local', password: 'guru-teacher-mode' },
}

const inflight = new Map<Role, Promise<Me>>()

export function getSavedMode(): Role {
  try {
    return localStorage.getItem(MODE_STORAGE_KEY) === 'teacher' ? 'teacher' : 'student'
  } catch {
    return 'student'
  }
}

export function saveMode(role: Role) {
  try {
    localStorage.setItem(MODE_STORAGE_KEY, role)
  } catch {
    // Mode still applies for this visit.
  }
}

async function resolveRoleSession(role: Role, language: Language): Promise<Me> {
  const account = DEMO_ACCOUNTS[role]
  try {
    return await api.signIn({ email: account.email, password: account.password })
  } catch (error) {
    if (error instanceof ApiError && error.code === 'wrong_credentials') {
      try {
        return await api.signUp({ ...account, role, language })
      } catch (signupError) {
        if (signupError instanceof ApiError && signupError.code === 'email_taken') {
          return await api.signIn({ email: account.email, password: account.password })
        }
        throw signupError
      }
    }
    throw error
  }
}

export function enterRoleSession(role: Role, language: Language): Promise<Me> {
  saveMode(role)
  const existing = inflight.get(role)
  if (existing) return existing
  const promise = resolveRoleSession(role, language).finally(() => {
    inflight.delete(role)
  })
  inflight.set(role, promise)
  return promise
}

export const useMe = () => useQuery({ queryKey: ['me'], queryFn: api.me, staleTime: Infinity })

/** Replaces everything that was cached for the previous person. */
export function useEnter() {
  const client = useQueryClient()
  return (me: Me | null) => {
    client.removeQueries({ predicate: (query) => query.queryKey[0] !== 'me' })
    client.setQueryData(['me'], me)
  }
}

export function useAutoEnterRole(role: Role, active: boolean) {
  const { language } = useLanguage()
  const enter = useEnter()
  const mutation = useMutation({
    mutationFn: (target: Role) => enterRoleSession(target, language),
    onSuccess: (user) => {
      if (getSavedMode() === user.role) enter(user)
    },
  })
  const { mutate, isPending, isError, isSuccess } = mutation

  useEffect(() => {
    if (active && !isPending && !isError && !isSuccess) {
      mutate(role)
    }
  }, [active, role, mutate, isPending, isError, isSuccess])

  return { error: mutation.error, retry: () => mutate(role) }
}

type SampleModeTuple = [boolean, Dispatch<SetStateAction<boolean>>]

const SampleModeContext = createContext<SampleModeTuple | null>(null)

export const SampleModeProvider = SampleModeContext.Provider

/** Shares the "Sample Data" toggle state between Shell's sidebar and the active Home view. */
export function useSampleMode(): SampleModeTuple {
  const ctx = useContext(SampleModeContext)
  const local = useState(false)
  return ctx ?? local
}

export function useTitle(title: string | undefined) {
  const { t } = useLanguage()
  useEffect(() => {
    document.title = title ? `${title} · ${t.appName}` : `${t.appName} · ${t.tagline}`
  }, [title, t])
}
