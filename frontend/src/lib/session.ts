import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { api } from './api'
import { useLanguage } from './language'
import type { Me } from './types'

export const useMe = () => useQuery({ queryKey: ['me'], queryFn: api.me, staleTime: Infinity })

/** Replaces everything that was cached for the previous person. */
export function useEnter() {
  const client = useQueryClient()
  return (me: Me | null) => {
    client.removeQueries({ predicate: (query) => query.queryKey[0] !== 'me' })
    client.setQueryData(['me'], me)
  }
}

export function useTitle(title: string | undefined) {
  const { t } = useLanguage()
  useEffect(() => {
    document.title = title ? `${title} · ${t.appName}` : `${t.appName} · ${t.tagline}`
  }, [title, t])
}
