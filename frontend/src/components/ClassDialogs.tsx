import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type SyntheticEvent } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useEnter } from '../lib/session'
import { Button, Dialog, ErrorNote, Field } from './ui'

interface Props {
  open: boolean
  onClose: () => void
}

export function JoinClassDialog({ open, onClose }: Props) {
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
        <Field label={t.classCode} value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} maxLength={12} autoComplete="off" spellCheck={false} />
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

export function CreateClassDialog({ open, onClose }: Props) {
  const { t } = useLanguage()
  return (
    <Dialog open={open} onClose={onClose} title={t.createClass}>
      <CreateClass onDone={onClose} />
    </Dialog>
  )
}

export function CreateClass({ onDone, className = '' }: { onDone?: () => void; className?: string }) {
  const { t } = useLanguage()
  const client = useQueryClient()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const create = useMutation({
    mutationFn: api.createClass,
    onSuccess: (item) => {
      void client.invalidateQueries({ queryKey: ['classes'] })
      setName('')
      onDone?.()
      void navigate(`/class/${item.id}`)
    },
  })
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (name.trim()) create.mutate(name)
  }
  return (
    <form onSubmit={submit} className={className}>
      <Field label={t.className} value={name} onChange={(event) => setName(event.target.value)} placeholder={t.classNamePlaceholder} maxLength={80} />
      <ErrorNote error={create.error} className="mt-3" />
      <Button type="submit" className="mt-4" busy={create.isPending} disabled={!name.trim()}>
        {t.create}
      </Button>
    </form>
  )
}
