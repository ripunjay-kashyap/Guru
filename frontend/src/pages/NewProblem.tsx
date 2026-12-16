import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type SyntheticEvent, type ReactNode } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { PhotoInput } from '../components/PhotoInput'
import { Button, ErrorNote, Segmented, Select } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { useLanguage } from '../lib/language'
import { preparePhoto } from '../lib/photo'
import { useMe, useTitle } from '../lib/session'

type Mode = 'photo' | 'type'

export function NewProblem() {
  const { t } = useLanguage()
  useTitle(t.newTitle)
  const { data: me } = useMe()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const client = useQueryClient()
  const classes = me?.classes ?? []
  const requestedClass = params.get('class')

  const [problemMode, setProblemMode] = useState<Mode>('photo')
  const [workMode, setWorkMode] = useState<Mode>('photo')
  const [problemText, setProblemText] = useState('')
  const [workText, setWorkText] = useState('')
  const [problemImage, setProblemImage] = useState<Blob | null>(null)
  const [workImage, setWorkImage] = useState<Blob | null>(null)
  const [classId, setClassId] = useState(() =>
    requestedClass && classes.some((item) => item.id === requestedClass) ? requestedClass : (classes[0]?.id ?? ''),
  )
  const [missing, setMissing] = useState<string | null>(null)

  const typedProblem = problemMode === 'type' ? problemText.trim() : ''
  const typedWork = workMode === 'type' ? workText.trim() : ''
  const problemPhoto = problemMode === 'photo' ? problemImage : null
  const workPhoto = workMode === 'photo' ? workImage : null
  const usesPhoto = problemPhoto !== null || workPhoto !== null
  // Everything was typed, so there is nothing to confirm: go straight to checking.
  const allTyped = typedProblem !== '' && typedWork !== ''

  const submit = useMutation({
    mutationFn: async () => {
      const created = await api.create({
        problemText: typedProblem,
        workingText: typedWork,
        problemImage: problemPhoto,
        workImage: workPhoto,
        classId,
      })
      return allTyped ? api.check(created.id, created.problem_text, created.steps.map((step) => step.text)) : created
    },
    onSuccess: (worksheet) => {
      client.setQueryData(['worksheet', worksheet.id], worksheet)
      void navigate(`/p/${worksheet.id}`)
    },
  })

  const hasDraft = [problemText, workText, problemImage, workImage].some(Boolean) && !submit.isSuccess
  useEffect(() => {
    if (!hasDraft) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [hasDraft])

  useEffect(() => {
    const paste = (event: ClipboardEvent) => {
      const image = Array.from(event.clipboardData?.files ?? []).find((file) => file.type.startsWith('image/'))
      if (!image) return
      event.preventDefault()
      const toProblem = problemMode === 'photo' && !problemImage
      const target = toProblem ? setProblemImage : setWorkImage
      if (!toProblem) setWorkMode('photo')
      preparePhoto(image).then(target, () => setMissing('bad_image'))
    }
    window.addEventListener('paste', paste)
    return () => window.removeEventListener('paste', paste)
  }, [problemMode, problemImage])

  const send = (event: SyntheticEvent) => {
    event.preventDefault()
    const problem = !typedProblem && !problemPhoto ? 'needProblem' : !problemPhoto && !typedWork && !workPhoto ? 'needWorking' : null
    setMissing(problem)
    if (!problem) submit.mutate()
  }
  const missingText = missing === 'needProblem' ? t.needProblem : missing === 'needWorking' ? t.needWorking : null

  return (
    <form onSubmit={send}>
      <h1 className="text-3xl sm:text-4xl">{t.newTitle}</h1>
      <div className="mt-7 grid gap-6 lg:grid-cols-2">
        <Half title={t.theProblem} mode={problemMode} onMode={setProblemMode}>
          {problemMode === 'photo' ? (
            <PhotoInput label={`${t.theProblem}: ${t.addPhoto}`} alt={t.problemPhotoAlt} value={problemImage} onChange={setProblemImage} />
          ) : (
            <TextArea label={t.theProblem} value={problemText} onChange={setProblemText} placeholder={t.problemPlaceholder} maxLength={4000} />
          )}
        </Half>
        <Half title={t.yourWorking} mode={workMode} onMode={setWorkMode}>
          {workMode === 'photo' ? (
            <PhotoInput label={`${t.yourWorking}: ${t.addPhoto}`} alt={t.workingPhotoAlt} value={workImage} onChange={setWorkImage} />
          ) : (
            <TextArea label={t.yourWorking} value={workText} onChange={setWorkText} placeholder={t.workingPlaceholder} maxLength={12000} />
          )}
          {problemPhoto && !workPhoto && !typedWork && <p className="mt-2.5 text-ink-2">{t.samephotoHint}</p>}
          {workMode === 'type' && <p className="mt-2.5 text-[0.9375rem] text-ink-3">{t.mathTip}</p>}
        </Half>
      </div>
      {missingText && <ErrorNote className="mt-6">{missingText}</ErrorNote>}
      <ErrorNote error={missing === 'bad_image' ? new ApiError(422, 'bad_image') : submit.error} className="mt-6" />
      <div className="mt-7 flex flex-wrap items-end justify-between gap-4">
        {classes.length > 0 ? (
          <Select
            label={t.forClass}
            value={classId}
            onChange={(event) => setClassId(event.target.value)}
            className="w-full sm:w-64"
            options={[...classes.map((item) => ({ value: item.id, label: item.name })), { value: '', label: t.noClass }]}
          />
        ) : (
          <span />
        )}
        <Button type="submit" busy={submit.isPending} className="w-full sm:w-auto">
          {submit.isPending && usesPhoto ? t.uploading : usesPhoto ? t.readPhotos : t.checkWorking}
        </Button>
      </div>
    </form>
  )
}

function Half({ title, mode, onMode, children }: { title: string; mode: Mode; onMode: (mode: Mode) => void; children: ReactNode }) {
  const { t } = useLanguage()
  return (
    <section aria-label={title} className="rounded-xl bg-sheet p-5 shadow-lift">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-xl">{title}</h2>
        <Segmented
          label={title}
          value={mode}
          onChange={onMode}
          small
          options={[
            { value: 'photo', label: t.photo },
            { value: 'type', label: t.type },
          ]}
        />
      </div>
      {children}
    </section>
  )
}

function TextArea({ label, value, onChange, placeholder, maxLength }: { label: string; value: string; onChange: (value: string) => void; placeholder: string; maxLength: number }) {
  return (
    <textarea
      aria-label={label}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      placeholder={placeholder}
      maxLength={maxLength}
      className="block min-h-44 w-full resize-y rounded-xl border border-line bg-sunk px-4 py-3 text-lg leading-relaxed placeholder:text-ink-3 hover:border-ink-3"
    />
  )
}
