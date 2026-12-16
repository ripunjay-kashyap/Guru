import { ApiError } from './api'

export const LONGEST_SECONDS = 45
const RATE = 16_000

export interface Recording {
  /** Settles once the recording has ended, by itself or through `stop`. Null when it was cancelled. */
  done: Promise<Blob | null>
  stop: () => void
  /** Throws away what was recorded and lets go of the microphone. */
  cancel: () => void
}

/** Microphones are only offered to pages on HTTPS or localhost, so an insecure page counts as unable to record. */
export function canRecord(): boolean {
  return typeof MediaRecorder !== 'undefined' && typeof OfflineAudioContext !== 'undefined' && 'mediaDevices' in navigator
}

export async function startRecording(): Promise<Recording> {
  let stream: MediaStream
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } })
  } catch (error) {
    throw new ApiError(0, microphoneProblem(error))
  }
  const release = () => stream.getTracks().forEach((track) => track.stop())
  let recorder: MediaRecorder
  const chunks: Blob[] = []
  let cancelled = false
  const ended = new Promise<void>((resolve, reject) => {
    try {
      recorder = new MediaRecorder(stream)
      recorder.ondataavailable = (event) => chunks.push(event.data)
      recorder.onstop = () => resolve()
      recorder.onerror = () => reject(new ApiError(0, 'mic_failed'))
      recorder.start()
    } catch {
      reject(new ApiError(0, 'mic_failed'))
    }
  })
  const stop = () => {
    if (recorder.state !== 'inactive') recorder.stop()
  }
  const limit = setTimeout(stop, LONGEST_SECONDS * 1000)
  const done = ended
    .finally(() => {
      clearTimeout(limit)
      release()
    })
    .then(() => (cancelled ? null : toWav(new Blob(chunks, { type: chunks[0]?.type ?? '' }))))
  return {
    done,
    stop,
    cancel: () => {
      cancelled = true
      stop()
    },
  }
}

function microphoneProblem(error: unknown): string {
  const name = (error as { name?: string } | null)?.name
  if (name === 'NotAllowedError' || name === 'SecurityError') return 'mic_denied'
  return name === 'NotFoundError' || name === 'OverconstrainedError' ? 'mic_missing' : 'mic_failed'
}

/** Browsers record in different formats. Decoding here means the server only ever sees one. */
export async function toWav(recorded: Blob): Promise<Blob> {
  let sound: AudioBuffer
  try {
    // Decoding also resamples to the rate of the context.
    sound = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await recorded.arrayBuffer())
  } catch {
    throw new ApiError(0, 'bad_audio')
  }
  const channels = Array.from({ length: sound.numberOfChannels }, (_, i) => sound.getChannelData(i))
  const mono = Float32Array.from({ length: sound.length }, (_, i) => channels.reduce((sum, channel) => sum + (channel[i] ?? 0), 0) / channels.length)
  return encodeWav(mono, sound.sampleRate)
}

/** 16-bit mono WAV. */
export function encodeWav(samples: Float32Array, rate: number): Blob {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2))
  const text = (at: number, value: string) => Array.from(value).forEach((letter, i) => view.setUint8(at + i, letter.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // plain PCM
  view.setUint16(22, 1, true) // one channel
  view.setUint32(24, rate, true)
  view.setUint32(28, rate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  samples.forEach((sample, i) => {
    const level = Math.max(-1, Math.min(1, sample))
    view.setInt16(44 + i * 2, Math.round(level < 0 ? level * 0x8000 : level * 0x7fff), true)
  })
  return new Blob([view], { type: 'audio/wav' })
}
