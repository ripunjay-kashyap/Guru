import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, FileText, Image as ImageIcon, MessageSquarePlus, Mic, Square, Trash2, Upload } from 'lucide-react'
import { useEffect, useId, useMemo, useRef, useState, type PointerEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button, ErrorNote, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { useTitle } from '../lib/session'
import { detectUploadKind, getUploadDraft, setUploadDraft, type UploadDraft } from '../lib/uploadDraft'

interface VoiceClip {
  blob: Blob
  url: string
  durationSec: number
}

interface DoubtPin {
  id: string
  page: number
  x: number
  y: number
  w: number
  h: number
  text: string
  voice: VoiceClip | null
}

interface DragBox {
  page: number
  startX: number
  startY: number
  currentX: number
  currentY: number
}

const formatDuration = (sec: number) => `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`

function canvasToJpeg(canvas: HTMLCanvasElement): Promise<Blob | null> {
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), 'image/jpeg', 0.92)
  })
}

export function DoubtPreviewPage() {
  const { t } = useLanguage()
  const navigate = useNavigate()
  const client = useQueryClient()
  const fileInputId = useId()
  useTitle(t.previewTitle)

  const [draft, setDraft] = useState<UploadDraft | null>(() => getUploadDraft())
  const [fallbackImageUrl, setFallbackImageUrl] = useState<string | null>(null)
  const [pdfPages, setPdfPages] = useState<number>(0)
  const [pdfLoading, setPdfLoading] = useState(false)
  const [pdfError, setPdfError] = useState<string | null>(null)

  const [pins, setPins] = useState<DoubtPin[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [drag, setDrag] = useState<DragBox | null>(null)
  const [composerText, setComposerText] = useState('')
  const [composerVoice, setComposerVoice] = useState<VoiceClip | null>(null)

  const [recording, setRecording] = useState(false)
  const [recordSeconds, setRecordSeconds] = useState(0)
  const [micError, setMicError] = useState<string | null>(null)

  const canvasMap = useRef(new Map<number, HTMLCanvasElement>())
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const timerRef = useRef<number | null>(null)
  const recordStartRef = useRef<number>(0)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Create object URL synchronously in browsers, with async FileReader fallback for jsdom
  const directImageUrl = useMemo(() => {
    if (draft?.kind !== 'image') return null
    try {
      return URL.createObjectURL(draft.file)
    } catch {
      return null
    }
  }, [draft])

  useEffect(() => {
    if (directImageUrl) {
      return () => URL.revokeObjectURL(directImageUrl)
    }
    if (draft?.kind !== 'image') return
    let cancelled = false
    const reader = new FileReader()
    reader.onload = () => {
      if (!cancelled && typeof reader.result === 'string') setFallbackImageUrl(reader.result)
    }
    reader.readAsDataURL(draft.file)
    return () => {
      cancelled = true
    }
  }, [draft, directImageUrl])

  const imageUrl = directImageUrl ?? (draft?.kind === 'image' ? fallbackImageUrl : null)

  // Render PDF pages onto canvases with pdfjs-dist
  useEffect(() => {
    if (draft?.kind !== 'pdf') return
    const controller = new AbortController()
    const isAborted = () => controller.signal.aborted

    void (async () => {
      setPdfLoading(true)
      setPdfError(null)
      try {
        const pdfjs = await import('pdfjs-dist')
        const workerMod = await import('pdfjs-dist/build/pdf.worker.min.mjs?url')
        pdfjs.GlobalWorkerOptions.workerSrc = workerMod.default
        const buffer = await draft.file.arrayBuffer()
        const doc = await pdfjs.getDocument({ data: buffer }).promise
        if (isAborted()) return
        setPdfPages(doc.numPages)
        setPdfLoading(false)

        // Wait one frame so canvas elements mount
        await new Promise((resolve) => window.requestAnimationFrame(resolve))
        for (let pageNumber = 1; pageNumber <= doc.numPages; pageNumber += 1) {
          if (isAborted()) break
          const page = await doc.getPage(pageNumber)
          const canvas = canvasMap.current.get(pageNumber)
          if (!canvas) continue
          const baseViewport = page.getViewport({ scale: 1.5 })
          const dpr = Math.min(window.devicePixelRatio || 1, 2)
          canvas.width = Math.floor(baseViewport.width * dpr)
          canvas.height = Math.floor(baseViewport.height * dpr)
          canvas.style.aspectRatio = `${baseViewport.width} / ${baseViewport.height}`
          const ctx = canvas.getContext('2d')
          if (!ctx) continue
          ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
          await page.render({ canvasContext: ctx, canvas, viewport: baseViewport }).promise
        }
      } catch {
        if (!isAborted()) {
          setPdfLoading(false)
          setPdfError(t.invalidFileType)
        }
      }
    })()

    return () => {
      controller.abort()
    }
  }, [draft, t.invalidFileType])

  // Clean up mic stream on unmount
  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearInterval(timerRef.current)
      streamRef.current?.getTracks().forEach((track) => track.stop())
    }
  }, [])

  const selectPin = (pin: DoubtPin | null) => {
    setSelectedId(pin?.id ?? null)
    setComposerText(pin?.text ?? '')
    setComposerVoice(pin?.voice ?? null)
    window.setTimeout(() => textareaRef.current?.focus(), 0)
  }

  const startDrag = (page: number, event: PointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return
    const rect = event.currentTarget.getBoundingClientRect()
    const x = Math.min(100, Math.max(0, ((event.clientX - rect.left) / rect.width) * 100))
    const y = Math.min(100, Math.max(0, ((event.clientY - rect.top) / rect.height) * 100))
    if (typeof event.currentTarget.setPointerCapture === 'function') {
      event.currentTarget.setPointerCapture(event.pointerId)
    }
    setDrag({ page, startX: x, startY: y, currentX: x, currentY: y })
  }

  const moveDrag = (event: PointerEvent<HTMLDivElement>) => {
    if (!drag) return
    const rect = event.currentTarget.getBoundingClientRect()
    const x = Math.min(100, Math.max(0, ((event.clientX - rect.left) / rect.width) * 100))
    const y = Math.min(100, Math.max(0, ((event.clientY - rect.top) / rect.height) * 100))
    setDrag((now) => (now ? { ...now, currentX: x, currentY: y } : null))
  }

  const endDrag = () => {
    if (!drag) return
    const left = Math.min(drag.startX, drag.currentX)
    const top = Math.min(drag.startY, drag.currentY)
    const width = Math.abs(drag.currentX - drag.startX)
    const height = Math.abs(drag.currentY - drag.startY)
    const isBox = width >= 1.8 || height >= 1.8
    const newPin: DoubtPin = {
      id: crypto.randomUUID(),
      page: drag.page,
      x: isBox ? left : drag.currentX,
      y: isBox ? top : drag.currentY,
      w: isBox ? width : 0,
      h: isBox ? height : 0,
      text: '',
      voice: null,
    }
    setDrag(null)
    setPins((now) => [...now, newPin])
    selectPin(newPin)
  }

  const startRecording = async () => {
    setMicError(null)
    if (typeof MediaRecorder === 'undefined') {
      setMicError(t.micUnavailable)
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      const recorder = new MediaRecorder(stream)
      const chunks: Blob[] = []
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data)
      }
      recorder.onstop = () => {
        const elapsed = Math.max(1, Math.round((Date.now() - recordStartRef.current) / 1000))
        const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' })
        const url = URL.createObjectURL(blob)
        const clip: VoiceClip = { blob, url, durationSec: elapsed }
        setComposerVoice((prev) => {
          if (prev) URL.revokeObjectURL(prev.url)
          return clip
        })
        if (selectedId) {
          setPins((now) => now.map((pin) => (pin.id === selectedId ? { ...pin, voice: clip } : pin)))
        }
        stream.getTracks().forEach((track) => track.stop())
        streamRef.current = null
      }
      recordStartRef.current = Date.now()
      setRecordSeconds(0)
      recorder.start()
      mediaRecorderRef.current = recorder
      setRecording(true)
      timerRef.current = window.setInterval(() => {
        setRecordSeconds(Math.round((Date.now() - recordStartRef.current) / 1000))
      }, 250)
    } catch {
      setMicError(t.micUnavailable)
    }
  }

  const stopRecording = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current)
      timerRef.current = null
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop()
    }
    setRecording(false)
  }

  const saveComposer = () => {
    const trimmed = composerText.trim()
    if (!trimmed && !composerVoice) return
    if (selectedId) {
      setPins((now) => now.map((pin) => (pin.id === selectedId ? { ...pin, text: trimmed, voice: composerVoice } : pin)))
    } else {
      const newPin: DoubtPin = {
        id: crypto.randomUUID(),
        page: 1,
        x: 50,
        y: 35,
        w: 0,
        h: 0,
        text: trimmed,
        voice: composerVoice,
      }
      setPins((now) => [...now, newPin])
      setSelectedId(newPin.id)
    }
  }

  const removePin = (id: string) => {
    setPins((now) => {
      const target = now.find((p) => p.id === id)
      if (target?.voice) URL.revokeObjectURL(target.voice.url)
      return now.filter((p) => p.id !== id)
    })
    if (selectedId === id) {
      setSelectedId(null)
      setComposerText('')
      setComposerVoice(null)
    }
  }

  const upload = useMutation({
    mutationFn: async () => {
      if (!draft) throw new Error('no_draft')
      // Merge active composer edits into pins before submitting
      const trimmed = composerText.trim()
      let effectivePins = pins
      if (selectedId && (trimmed || composerVoice)) {
        effectivePins = pins.map((pin) => (pin.id === selectedId ? { ...pin, text: trimmed, voice: composerVoice } : pin))
      } else if (!selectedId && (trimmed || composerVoice)) {
        effectivePins = [...pins, { id: 'draft', page: 1, x: 50, y: 35, w: 0, h: 0, text: trimmed, voice: composerVoice }]
      }

      let problemImage: Blob | null = draft.kind === 'image' ? draft.file : null
      if (draft.kind === 'pdf') {
        const targetPage = effectivePins[0]?.page ?? 1
        const canvas = canvasMap.current.get(targetPage) ?? canvasMap.current.get(1)
        if (canvas) problemImage = await canvasToJpeg(canvas)
      }

      const header = draft.assignmentTitle ? `${draft.classroomName} — ${draft.assignmentTitle}` : draft.classroomName
      const doubtLines = effectivePins
        .map((pin, idx) => {
          const parts = [pin.text.trim(), pin.voice ? `[${t.voiceAttached} ${formatDuration(pin.voice.durationSec)}]` : ''].filter(Boolean)
          return parts.length > 0 ? `${t.pageN(pin.page)} (${t.pinN(idx + 1)}): ${parts.join(' ')}` : ''
        })
        .filter(Boolean)

      const problemText = problemImage ? header : [header, ...doubtLines].filter(Boolean).join('\n')
      const workingText = doubtLines.join('\n')

      return api.create({
        problemText,
        workingText,
        problemImage,
        workImage: null,
        classId: draft.isSample ? '' : draft.classroomId,
      })
    },
    onSuccess: (worksheet) => {
      client.setQueryData(['worksheet', worksheet.id], worksheet)
      setUploadDraft(null)
      void navigate(`/p/${worksheet.id}`)
    },
  })

  const pickDirectFile = (file: File | undefined) => {
    if (!file) return
    const kind = detectUploadKind(file)
    if (!kind) return
    const next: UploadDraft = { file, kind, classroomId: '', classroomName: t.yourClasses, isSample: true }
    setUploadDraft(next)
    setDraft(next)
    setPins([])
    selectPin(null)
  }

  const backPath = draft?.classroomId ? `/classroom/${draft.classroomId}` : '/'
  const pages = draft?.kind === 'pdf' ? Array.from({ length: pdfPages }, (_, idx) => idx + 1) : draft?.kind === 'image' ? [1] : []
  const selectedPinIndex = selectedId ? pins.findIndex((pin) => pin.id === selectedId) : -1

  return (
    <div className="space-y-5">
      {/* Header row */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <Link to={backPath} className="inline-flex items-center gap-1.5 rounded-full text-[0.9375rem] font-medium text-ink-2 hover:text-ink">
            <ArrowLeft aria-hidden className="size-4" />
            <span>{draft?.classroomName ?? t.backToOverview}</span>
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{t.previewTitle}</h1>
            {draft && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-sheet px-3 py-1 text-xs font-medium text-ink-2">
                {draft.kind === 'pdf' ? <FileText aria-hidden className="size-3.5" /> : <ImageIcon aria-hidden className="size-3.5" />}
                <span className="max-w-48 truncate">{draft.file.name}</span>
              </span>
            )}
          </div>
          {draft?.assignmentTitle && <p className="text-[0.9375rem] text-ink-3">{draft.assignmentTitle}</p>}
        </div>

        {draft && (
          <Button onClick={() => upload.mutate()} busy={upload.isPending}>
            <Upload aria-hidden className="size-4" />
            <span>{t.uploadWork}</span>
          </Button>
        )}
      </div>

      {!draft ? (
        <div className="rounded-[var(--radius-2xs)] border border-line bg-sheet p-10 text-center shadow-[var(--shadow-xs)]">
          <input
            id={fileInputId}
            type="file"
            accept="application/pdf,.pdf,image/jpeg,image/png,image/webp"
            onChange={(event) => pickDirectFile(event.target.files?.[0])}
            className="sr-only"
          />
          <label htmlFor={fileInputId} className="mx-auto block max-w-md cursor-pointer space-y-3">
            <span className="mx-auto grid size-12 place-items-center rounded-full bg-sunk text-ink">
              <Upload aria-hidden className="size-5" />
            </span>
            <p className="text-lg font-semibold text-ink">{t.noFileSelected}</p>
            <p className="text-[0.9375rem] text-ink-3">{t.pdfOrImageTypes}</p>
          </label>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(21rem,1fr)]">
          {/* Left: Multi-page Interactive Figma-style Canvas */}
          <section className="space-y-4 rounded-[var(--radius-2xs)] border border-line bg-sunk/60 p-4 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2 rounded-full border border-line bg-sheet px-3.5 py-1 text-xs font-medium text-ink-2">
                <MessageSquarePlus aria-hidden className="size-3.5 text-ink" />
                <span>{t.dragCanvasHint}</span>
              </span>
              {pages.length > 0 && (
                <span className="text-xs font-medium text-ink-3 tabular-nums">
                  {pages.length} {pages.length === 1 ? t.pageN(1) : `${t.pageN(1)}–${pages.length}`}
                </span>
              )}
            </div>

            {pdfLoading && (
              <div className="space-y-4">
                <Skeleton className="h-96 w-full rounded-2xl" />
              </div>
            )}
            {pdfError && <ErrorNote>{pdfError}</ErrorNote>}

            <div className="space-y-6">
              {pages.map((pageNumber) => {
                const pagePins = pins.filter((pin) => pin.page === pageNumber)
                const activeDrag = drag?.page === pageNumber ? drag : null
                return (
                  <div key={pageNumber} className="space-y-2">
                    <p className="text-xs font-semibold tracking-wide text-ink-3 uppercase">{t.pageN(pageNumber)}</p>
                    <div
                      role="region"
                      aria-label={t.pageN(pageNumber)}
                      onPointerDown={(event) => startDrag(pageNumber, event)}
                      onPointerMove={moveDrag}
                      onPointerUp={endDrag}
                      className="relative cursor-crosshair overflow-hidden rounded-2xl border border-line bg-sheet shadow-[var(--shadow-xs)] select-none touch-none"
                    >
                      {draft.kind === 'image' && imageUrl ? (
                        <img src={imageUrl} alt={draft.file.name} draggable={false} className="block max-h-[75vh] w-full object-contain" />
                      ) : (
                        <canvas
                          ref={(node) => {
                            if (node) canvasMap.current.set(pageNumber, node)
                            else canvasMap.current.delete(pageNumber)
                          }}
                          className="block w-full bg-sheet"
                        />
                      )}

                      {/* Live drag region */}
                      {activeDrag && (
                        <div
                          aria-hidden
                          className="pointer-events-none absolute rounded-lg border-2 border-fg bg-fg/12"
                          style={{
                            left: `${Math.min(activeDrag.startX, activeDrag.currentX)}%`,
                            top: `${Math.min(activeDrag.startY, activeDrag.currentY)}%`,
                            width: `${Math.abs(activeDrag.currentX - activeDrag.startX)}%`,
                            height: `${Math.abs(activeDrag.currentY - activeDrag.startY)}%`,
                          }}
                        />
                      )}

                      {/* Saved Figma-style region boxes & numbered comment pins */}
                      {pagePins.map((pin) => {
                        const globalIndex = pins.findIndex((p) => p.id === pin.id) + 1
                        const isSelected = pin.id === selectedId
                        const pinLeft = pin.w > 0 ? Math.min(96, pin.x + pin.w) : pin.x
                        const pinTop = pin.y
                        return (
                          <div key={pin.id}>
                            {(pin.w > 0 || pin.h > 0) && (
                              <div
                                aria-hidden
                                className={`pointer-events-none absolute rounded-lg border-2 transition-colors ${
                                  isSelected ? 'border-fg bg-fg/15' : 'border-fg/60 bg-fg/8'
                                }`}
                                style={{
                                  left: `${pin.x}%`,
                                  top: `${pin.y}%`,
                                  width: `${pin.w}%`,
                                  height: `${pin.h}%`,
                                }}
                              />
                            )}
                            <button
                              type="button"
                              onPointerDown={(event) => event.stopPropagation()}
                              onClick={() => selectPin(pin)}
                              aria-label={t.pinN(globalIndex)}
                              style={{ left: `${pinLeft}%`, top: `${pinTop}%` }}
                              className={`pressable absolute z-10 grid size-7 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full rounded-bl-xs text-xs font-bold shadow-md ring-2 ring-sheet transition-transform ${
                                isSelected ? 'scale-110 bg-fg text-on-fg' : 'bg-sheet text-fg hover:scale-105'
                              }`}
                            >
                              {globalIndex}
                            </button>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                )
              })}
            </div>
          </section>

          {/* Right: Doubt Composer (Text + Voice) & Pinned List */}
          <aside className="space-y-5 xl:sticky xl:top-6 xl:self-start">
            <div className="rounded-[var(--radius-2xs)] border border-line bg-sheet p-5 shadow-[var(--shadow-xs)]">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-[1.0625rem] font-semibold">
                  {selectedPinIndex >= 0 ? `${t.pinN(selectedPinIndex + 1)} · ${t.pageN(pins[selectedPinIndex]?.page ?? 1)}` : t.doubtsTitle}
                </h2>
                {selectedId && (
                  <button
                    type="button"
                    onClick={() => removePin(selectedId)}
                    aria-label={t.removeDoubt}
                    className="pressable grid size-8 place-items-center rounded-full text-ink-3 hover:bg-red-wash hover:text-red"
                  >
                    <Trash2 aria-hidden className="size-4" />
                  </button>
                )}
              </div>

              <textarea
                ref={textareaRef}
                rows={3}
                value={composerText}
                onChange={(event) => {
                  const next = event.target.value
                  setComposerText(next)
                  if (selectedId) {
                    setPins((now) => now.map((pin) => (pin.id === selectedId ? { ...pin, text: next } : pin)))
                  }
                }}
                placeholder={t.doubtPlaceholder}
                aria-label={t.doubtPlaceholder}
                className="mt-3 w-full resize-y rounded-2xl border border-line bg-sunk/40 p-3.5 text-[0.9375rem] text-ink placeholder:text-ink-3 hover:border-ink-3"
              />

              {/* Voice Doubt Controls */}
              <div className="mt-3 space-y-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  {!recording ? (
                    <Button variant="secondary" small onClick={() => void startRecording()}>
                      <Mic aria-hidden className="size-4" />
                      <span>{t.recordVoice}</span>
                    </Button>
                  ) : (
                    <Button variant="danger" small onClick={stopRecording}>
                      <Square aria-hidden className="size-3.5 fill-current" />
                      <span>
                        {t.stopRecording} · {formatDuration(recordSeconds)}
                      </span>
                    </Button>
                  )}
                  <Button
                    small
                    onClick={saveComposer}
                    disabled={!composerText.trim() && !composerVoice}
                  >
                    {t.saveDoubt}
                  </Button>
                </div>

                {micError && <ErrorNote>{micError}</ErrorNote>}

                {composerVoice && (
                  <div className="flex items-center gap-2 rounded-2xl border border-line bg-sunk/40 px-3 py-2">
                    <audio controls src={composerVoice.url} className="h-8 min-w-0 flex-1" />
                    <span className="text-xs font-medium text-ink-3 tabular-nums">{formatDuration(composerVoice.durationSec)}</span>
                    <button
                      type="button"
                      onClick={() => {
                        URL.revokeObjectURL(composerVoice.url)
                        setComposerVoice(null)
                        if (selectedId) {
                          setPins((now) => now.map((pin) => (pin.id === selectedId ? { ...pin, voice: null } : pin)))
                        }
                      }}
                      aria-label={t.removeVoice}
                      className="pressable grid size-7 shrink-0 place-items-center rounded-full text-ink-3 hover:bg-red-wash hover:text-red"
                    >
                      <Trash2 aria-hidden className="size-3.5" />
                    </button>
                  </div>
                )}
              </div>
            </div>

            {/* Pinned Doubts Thread */}
            <section className="rounded-[var(--radius-2xs)] border border-line bg-sheet p-5 shadow-[var(--shadow-xs)]">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-[1.0625rem] font-semibold">{t.doubtsTitle}</h2>
                <span className="rounded-full border border-line bg-sunk px-2.5 py-0.5 text-xs font-medium text-ink-2 tabular-nums">
                  {pins.length}
                </span>
              </div>

              {pins.length === 0 ? (
                <p className="mt-3 text-[0.875rem] text-ink-3">{t.noDoubtsYet}</p>
              ) : (
                <ul className="mt-3 divide-y divide-rule">
                  {pins.map((pin, idx) => (
                    <li key={pin.id} className="py-2.5 first:pt-0 last:pb-0">
                      <div
                        className={`flex items-start justify-between gap-2 rounded-xl px-2.5 py-2 transition-colors ${
                          pin.id === selectedId ? 'bg-pen-wash' : 'hover:bg-sunk/60'
                        }`}
                      >
                        <button type="button" onClick={() => selectPin(pin)} className="min-w-0 flex-1 text-left">
                          <p className="text-xs font-semibold text-ink-3">
                            {t.pinN(idx + 1)} · {t.pageN(pin.page)}
                          </p>
                          <p className="mt-0.5 text-[0.9375rem] text-ink">
                            {pin.text || (pin.voice ? `${t.voiceAttached} (${formatDuration(pin.voice.durationSec)})` : t.doubtPlaceholder)}
                          </p>
                          {pin.voice && pin.text && (
                            <p className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-ink-2">
                              <Mic aria-hidden className="size-3" />
                              <span>
                                {t.voiceAttached} · {formatDuration(pin.voice.durationSec)}
                              </span>
                            </p>
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => removePin(pin.id)}
                          aria-label={t.removeDoubt}
                          className="pressable grid size-7 shrink-0 place-items-center rounded-full text-ink-3 hover:bg-red-wash hover:text-red"
                        >
                          <Trash2 aria-hidden className="size-3.5" />
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}

              <ErrorNote error={upload.error} className="mt-3" />

              <Button className="mt-4 w-full" onClick={() => upload.mutate()} busy={upload.isPending}>
                <Upload aria-hidden className="size-4" />
                <span>{t.uploadWork}</span>
              </Button>
            </section>
          </aside>
        </div>
      )}
    </div>
  )
}
