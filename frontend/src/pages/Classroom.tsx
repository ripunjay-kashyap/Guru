import { useMutation } from '@tanstack/react-query'
import { ArrowLeft, BookOpen, ClipboardList, FileText, Image as ImageIcon, Upload, X } from 'lucide-react'
import { useId, useState, type DragEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Button, Confirm, Dialog, ErrorNote } from '../components/ui'
import { api } from '../lib/api'
import { BANNER_THEMES, initials, SAMPLE_CLASSROOMS } from '../lib/classrooms'
import { useLanguage } from '../lib/language'
import { useEnter, useMe, useTitle } from '../lib/session'
import { detectUploadKind, setUploadDraft } from '../lib/uploadDraft'
import { NotFound } from './Problems'

const MAX_BYTES = 12 * 1024 * 1024

export function ClassroomPage() {
  const { id = '' } = useParams()
  const { t, pick } = useLanguage()
  const { data: me } = useMe()
  const enter = useEnter()
  const navigate = useNavigate()
  const [confirmLeave, setConfirmLeave] = useState(false)
  const [uploadTarget, setUploadTarget] = useState<{ open: boolean; assignmentTitle?: string }>({ open: false })

  const leave = useMutation({
    mutationFn: api.leaveClass,
    onSuccess: (next) => {
      enter(next)
      void navigate('/')
    },
  })

  const sample = SAMPLE_CLASSROOMS.find((item) => item.id === id)
  const enrolledIndex = me?.classes.findIndex((item) => item.id === id) ?? -1
  const enrolled = enrolledIndex >= 0 ? me?.classes[enrolledIndex] : undefined

  const title = sample ? pick(sample.name) : enrolled?.name
  useTitle(title)

  if (!sample && !enrolled) return <NotFound />

  const className = sample ? pick(sample.name) : (enrolled?.name ?? '')
  const teacher = sample ? sample.teacher : (enrolled?.teacher ?? '')
  const code = sample ? sample.code : null
  const banner = sample ? sample.banner : (BANNER_THEMES[enrolledIndex % BANNER_THEMES.length] ?? '')
  const subject = sample ? pick(sample.subject) : null
  const about = sample ? pick(sample.about) : null
  const assignments = sample?.assignments ?? []

  return (
    <div className="space-y-6">
      <div>
        <Link to="/" className="inline-flex items-center gap-1.5 rounded-full text-[0.9375rem] font-medium text-ink-2 hover:text-ink">
          <ArrowLeft aria-hidden className="size-4" />
          <span>{t.backToOverview}</span>
        </Link>
      </div>

      {/* Classroom Banner Header Card */}
      <section className="overflow-hidden rounded-[var(--radius-2xs)] border border-line bg-sheet shadow-[var(--shadow-xs)]">
        <div className={`relative flex min-h-36 flex-col justify-end overflow-hidden px-6 py-6 text-white sm:px-8 ${banner}`}>
          <div aria-hidden className="pointer-events-none absolute -top-10 -right-8 size-44 rounded-full bg-white/10" />
          <div aria-hidden className="pointer-events-none absolute -right-12 -bottom-14 size-36 rounded-full bg-white/5" />
          <div className="relative min-w-0 pr-16">
            <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">{className}</h1>
            <p className="mt-1 text-[0.9375rem] text-white/85">{t.taughtBy(teacher)}</p>
          </div>
        </div>

        <div className="relative -mt-8 flex justify-end px-6 sm:px-8">
          <span
            aria-hidden
            className="grid size-16 place-items-center rounded-full bg-fg text-lg font-semibold text-on-fg ring-4 ring-sheet shadow-sm"
          >
            {initials(teacher)}
          </span>
        </div>

        <div className="px-6 pt-1 pb-6 sm:px-8">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1.5">
              <h2 className="text-sm font-semibold tracking-wide text-ink-3 uppercase">{t.classDetails}</h2>
              {subject && <p className="text-[0.9375rem] font-medium text-ink">{subject}</p>}
              {about && <p className="max-w-2xl text-[0.9375rem] text-ink-2">{about}</p>}
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              {code && (
                <span className="inline-flex items-center rounded-full border border-line bg-sunk px-3.5 py-1.5 font-mono text-xs font-semibold tracking-wider text-ink">
                  {code}
                </span>
              )}
              {enrolled && (
                <Button variant="secondary" small onClick={() => setConfirmLeave(true)}>
                  {t.leave}
                </Button>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Assignments List */}
      <section aria-labelledby="assignments" className="space-y-4">
        <div className="flex items-center gap-2.5">
          <h2 id="assignments" className="text-xl font-semibold tracking-tight text-ink">
            {t.assignments}
          </h2>
          <span className="rounded-full border border-line bg-sheet px-2.5 py-0.5 text-xs font-medium text-ink-2 tabular-nums">
            {assignments.length}
          </span>
        </div>

        {assignments.length === 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-2xs)] border border-line bg-sheet p-6 shadow-[var(--shadow-xs)]">
            <div className="flex items-center gap-3 text-ink-2">
              <BookOpen aria-hidden className="size-5 shrink-0 text-ink-3" />
              <p className="text-[0.9375rem]">{t.noAssignmentsYet}</p>
            </div>
            <Button onClick={() => setUploadTarget({ open: true })}>
              <Upload aria-hidden className="size-4" />
              <span>{t.uploadWork}</span>
            </Button>
          </div>
        ) : (
          <ul className="space-y-4">
            {assignments.map((item) => {
              const assignmentTitle = pick(item.title)
              return (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-2xs)] border border-line bg-sheet p-6 shadow-[var(--shadow-xs)]"
                >
                  <div className="flex min-w-0 flex-1 items-start gap-4">
                    <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-sunk text-ink-2 ring-1 ring-line">
                      <ClipboardList aria-hidden className="size-5" />
                    </span>
                    <div className="min-w-0 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                            item.kind === 'due' ? 'bg-red-wash text-red' : 'bg-pen-wash text-ink'
                          }`}
                        >
                          {pick(item.due)}
                        </span>
                        <span className="text-xs font-medium text-ink-3">{pick(item.topic)}</span>
                      </div>
                      <h3 className="text-lg font-semibold text-ink">{assignmentTitle}</h3>
                      <p className="max-w-2xl text-[0.9375rem] text-ink-2">{pick(item.details)}</p>
                    </div>
                  </div>
                  <Button onClick={() => setUploadTarget({ open: true, assignmentTitle })}>
                    <Upload aria-hidden className="size-4" />
                    <span>{t.uploadWork}</span>
                  </Button>
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <UploadFileDialog
        open={uploadTarget.open}
        onClose={() => setUploadTarget({ open: false })}
        classroomId={id}
        classroomName={className}
        assignmentTitle={uploadTarget.assignmentTitle}
        isSample={Boolean(sample)}
      />

      <Confirm
        open={confirmLeave}
        onClose={() => setConfirmLeave(false)}
        title={t.leaveTitle(className)}
        body={t.leaveBody}
        action={t.leave}
        busy={leave.isPending}
        error={leave.error}
        onConfirm={() => leave.mutate(id)}
      />
    </div>
  )
}

function UploadFileDialog({
  open,
  onClose,
  classroomId,
  classroomName,
  assignmentTitle,
  isSample,
}: {
  open: boolean
  onClose: () => void
  classroomId: string
  classroomName: string
  assignmentTitle?: string
  isSample: boolean
}) {
  const { t } = useLanguage()
  const navigate = useNavigate()
  const inputId = useId()
  const [selected, setSelected] = useState<{ file: File; kind: 'pdf' | 'image' } | null>(null)
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleClose = () => {
    setSelected(null)
    setError(null)
    onClose()
  }

  const pickFile = (file: File | undefined) => {
    if (!file) return
    const kind = detectUploadKind(file)
    if (!kind) {
      setError(t.invalidFileType)
      return
    }
    if (file.size > MAX_BYTES) {
      setError(t.fileTooLarge)
      return
    }
    setError(null)
    setSelected({ file, kind })
  }

  const onDrop = (event: DragEvent) => {
    event.preventDefault()
    setDragging(false)
    pickFile(event.dataTransfer.files[0])
  }

  const goPreview = () => {
    if (!selected) return
    setUploadDraft({
      file: selected.file,
      kind: selected.kind,
      classroomId,
      classroomName,
      assignmentTitle,
      isSample,
    })
    onClose()
    void navigate('/preview')
  }

  const sizeLabel = selected
    ? selected.file.size >= 1024 * 1024
      ? `${(selected.file.size / (1024 * 1024)).toFixed(1)} MB`
      : `${Math.max(1, Math.round(selected.file.size / 1024))} KB`
    : ''

  return (
    <Dialog open={open} onClose={handleClose} title={t.uploadPopupTitle}>
      <div className="space-y-4">
        <p className="text-[0.9375rem] text-ink-2">
          {assignmentTitle ? `${classroomName} · ${assignmentTitle}` : classroomName}
        </p>

        <div
          onDragOver={(event) => {
            event.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`rounded-2xl border border-dashed p-6 text-center transition-colors ${
            dragging ? 'border-fg bg-pen-wash' : 'border-line bg-sunk/50 hover:border-ink-3'
          }`}
        >
          <input
            id={inputId}
            type="file"
            accept="application/pdf,.pdf,image/jpeg,image/png,image/webp"
            onChange={(event) => pickFile(event.target.files?.[0])}
            className="sr-only"
          />
          <label htmlFor={inputId} className="block cursor-pointer space-y-2">
            <span className="mx-auto grid size-11 place-items-center rounded-full bg-sheet text-ink shadow-[0_0_0_1px_var(--line)]">
              <Upload aria-hidden className="size-5" />
            </span>
            <p className="text-[0.9375rem] font-semibold text-ink">{t.choosePdfOrImage}</p>
            <p className="text-xs text-ink-3">
              {t.pdfOrImageTypes} · {t.uploadPopupHint}
            </p>
          </label>
        </div>

        {selected && (
          <div className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-sunk/40 px-4 py-3">
            <div className="flex min-w-0 items-center gap-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-fg text-on-fg">
                {selected.kind === 'pdf' ? <FileText aria-hidden className="size-4" /> : <ImageIcon aria-hidden className="size-4" />}
              </span>
              <div className="min-w-0">
                <p className="truncate text-[0.875rem] font-semibold text-ink">{selected.file.name}</p>
                <p className="text-xs text-ink-3">
                  {selected.kind.toUpperCase()} · {sizeLabel}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setSelected(null)}
              aria-label={t.removePhoto}
              className="pressable grid size-8 shrink-0 place-items-center rounded-full text-ink-3 hover:bg-sunk hover:text-ink"
            >
              <X aria-hidden className="size-4" />
            </button>
          </div>
        )}

        {error && <ErrorNote>{error}</ErrorNote>}

        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={handleClose}>
            {t.cancel}
          </Button>
          <Button onClick={goPreview} disabled={!selected}>
            {t.continueToPreview}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
