import { Mic, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { canRecord, startRecording, type Recording } from '../lib/recorder'
import { Button, ErrorNote, Spinner } from './ui'

interface SpeakButtonProps {
  /** Receives what was said, for the student to read and correct. Nothing is sent on its own. */
  onText: (text: string) => void
  disabled?: boolean
}

type Phase = 'idle' | 'starting' | 'recording' | 'writing'

export function SpeakButton({ onText, disabled = false }: SpeakButtonProps) {
  const { t, language } = useLanguage()
  const [phase, setPhase] = useState<Phase>('idle')
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState<unknown>(null)
  const recording = useRef<Recording | null>(null)
  const mounted = useRef(true)
  const deliver = useRef(onText)

  useEffect(() => {
    deliver.current = onText
  }, [onText])

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      recording.current?.cancel()
    }
  }, [])

  useEffect(() => {
    if (phase !== 'recording') return
    const started = Date.now()
    const tick = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 250)
    return () => clearInterval(tick)
  }, [phase])

  if (!canRecord()) return null

  const hasLeft = () => !mounted.current

  const speak = async () => {
    setError(null)
    setPhase('starting')
    try {
      const current = await startRecording()
      recording.current = current
      // The student may have left while the browser was asking for permission.
      if (hasLeft()) current.cancel()
      setSeconds(0)
      setPhase('recording')
      const audio = await current.done
      recording.current = null
      if (!audio || hasLeft()) return
      setPhase('writing')
      const { text } = await api.transcribe(audio, language)
      if (!hasLeft()) deliver.current(text)
    } catch (problem) {
      setError(problem)
    } finally {
      recording.current = null
      setPhase('idle')
    }
  }

  const listening = phase === 'recording'
  const waiting = phase === 'starting' || phase === 'writing'
  const press = () => {
    if (listening) recording.current?.stop()
    else if (!waiting) void speak()
  }

  return (
    <div className="flex min-w-0 flex-col items-start gap-2">
      <Button
        variant="secondary"
        small
        onClick={press}
        disabled={disabled && phase === 'idle'}
        // Not `disabled` while waiting: that would drop keyboard focus.
        aria-disabled={waiting || undefined}
        aria-busy={waiting || undefined}
        title={phase === 'idle' ? t.speakPrivacy : undefined}
        className={listening ? 'border-red text-red' : waiting ? 'opacity-60' : ''}
      >
        {waiting ? <Spinner /> : listening ? <Square aria-hidden className="size-3.5 animate-pulse fill-current" /> : <Mic aria-hidden className="size-4" />}
        {listening ? t.stopSpeaking : phase === 'writing' ? t.writingSpeech : t.speak}
        {listening && (
          <span aria-hidden className="tabular-nums">
            0:{String(seconds).padStart(2, '0')}
          </span>
        )}
      </Button>
      <span role="status" className="sr-only">
        {listening ? t.listening : phase === 'writing' ? t.writingSpeech : ''}
      </span>
      <ErrorNote error={error} />
    </div>
  )
}
