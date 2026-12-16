import { useMutation, useQueryClient } from '@tanstack/react-query'
import { createContext, use, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError } from './api'
import { strings, type Strings } from './strings'
import type { Bilingual, Language, Me } from './types'

const STORAGE_KEY = 'guru-language'

interface LanguageValue {
  language: Language
  setLanguage: (language: Language) => void
  t: Strings
  /** Picks the current language, or whichever one the text exists in. */
  pick: (text: Bilingual | null | undefined) => string
  errorText: (error: unknown) => string
  date: (iso: string) => string
}

const LanguageContext = createContext<LanguageValue | null>(null)

function initialLanguage(): Language {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === 'en' || saved === 'hi') return saved
  } catch {
    // Storage can be blocked. The browser's own language is a good second choice.
  }
  return navigator.language.startsWith('hi') ? 'hi' : 'en'
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLocal] = useState(initialLanguage)
  const client = useQueryClient()
  const remember = useMutation({ mutationFn: api.setLanguage, onSuccess: (me) => client.setQueryData(['me'], me) })
  const t = strings[language]

  useEffect(() => {
    document.documentElement.lang = language
    try {
      localStorage.setItem(STORAGE_KEY, language)
    } catch {
      // Nothing to do: the choice still applies to this visit.
    }
  }, [language])

  const value: LanguageValue = {
    language,
    t,
    setLanguage: (next) => {
      setLocal(next)
      if (client.getQueryData<Me | null>(['me'])) remember.mutate(next)
    },
    pick: (text) => text?.[language] ?? text?.en ?? text?.hi ?? '',
    errorText: (error) => {
      const code = error instanceof ApiError ? error.code : typeof error === 'string' ? error : 'internal'
      return t.errors[code] ?? t.errors.internal ?? ''
    },
    date: (iso) => describeDate(iso, language),
  }
  return <LanguageContext value={value}>{children}</LanguageContext>
}

export function describeDate(iso: string, language: Language, now = new Date()): string {
  const locale = language === 'hi' ? 'hi-IN-u-nu-latn' : 'en-IN'
  const then = new Date(iso)
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const days = Math.round((midnight(then) - midnight(now)) / 86_400_000)
  if (days > -7) return capitalise(new Intl.RelativeTimeFormat(locale, { numeric: 'auto' }).format(days, 'day'))
  const year = then.getFullYear() === now.getFullYear() ? undefined : 'numeric'
  return then.toLocaleDateString(locale, { day: 'numeric', month: 'short', year })
}

const capitalise = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

export function useLanguage(): LanguageValue {
  const value = use(LanguageContext)
  if (!value) throw new Error('useLanguage needs a LanguageProvider')
  return value
}
