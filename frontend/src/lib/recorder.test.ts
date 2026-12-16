import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { canRecord, encodeWav, LONGEST_SECONDS, startRecording, toWav } from './recorder'

const ascii = (view: DataView, at: number, length: number) => Array.from({ length }, (_, i) => String.fromCharCode(view.getUint8(at + i))).join('')

/** jsdom blobs have no `arrayBuffer`. */
const bytes = (blob: Blob) =>
  new Promise<DataView>((resolve) => {
    const reader = new FileReader()
    reader.onload = () => resolve(new DataView(reader.result as ArrayBuffer))
    reader.readAsArrayBuffer(blob)
  })

const track = { stop: vi.fn() }
const recorders: FakeRecorder[] = []

class FakeRecorder {
  state = 'inactive'
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  onerror: (() => void) | null = null
  constructor() {
    recorders.push(this)
  }
  start() {
    this.state = 'recording'
  }
  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['sound'], { type: 'audio/webm' }) })
    this.onstop?.()
  }
}

const decode = vi.fn()

beforeEach(() => {
  recorders.length = 0
  track.stop.mockClear()
  decode.mockReset().mockResolvedValue({ length: 2, sampleRate: 16_000, numberOfChannels: 2, getChannelData: (i: number) => Float32Array.from(i ? [0, 1] : [1, 1]) })
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  vi.stubGlobal('OfflineAudioContext', class { decodeAudioData = decode })
  Object.defineProperty(Blob.prototype, 'arrayBuffer', { configurable: true, value: () => Promise.resolve(new ArrayBuffer(1)) })
  allow(() => Promise.resolve({ getTracks: () => [track] }))
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
})

function allow(getUserMedia: () => Promise<unknown>) {
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } })
}

it('writes a correct 16-bit mono WAV file', async () => {
  const blob = encodeWav(Float32Array.from([0, 1, -1, 0.5, 3, -3]), 16_000)
  expect(blob.type).toBe('audio/wav')
  const view = await bytes(blob)
  expect(view.byteLength).toBe(44 + 12)
  expect([ascii(view, 0, 4), ascii(view, 8, 8), ascii(view, 36, 4)]).toEqual(['RIFF', 'WAVEfmt ', 'data'])
  expect([view.getUint32(4, true), view.getUint32(40, true)]).toEqual([48, 12])
  expect([view.getUint16(20, true), view.getUint16(22, true), view.getUint16(34, true)]).toEqual([1, 1, 16])
  expect([view.getUint32(24, true), view.getUint32(28, true)]).toEqual([16_000, 32_000])
  // Anything louder than full scale is held at full scale. Left alone it would wrap round into noise.
  expect([0, 1, 2, 3, 4, 5].map((i) => view.getInt16(44 + i * 2, true))).toEqual([0, 32767, -32768, 16384, 32767, -32768])
})

it('mixes both channels into one', async () => {
  const view = await bytes(await toWav(new Blob(['x'])))
  expect([view.getInt16(44, true), view.getInt16(46, true)]).toEqual([16384, 32767])
})

it('records until stopped and lets go of the microphone', async () => {
  const recording = await startRecording()
  expect(track.stop).not.toHaveBeenCalled()
  recording.stop()
  expect((await recording.done)?.type).toBe('audio/wav')
  expect(track.stop).toHaveBeenCalledOnce()
  recording.stop()
})

it('stops by itself at the limit', async () => {
  vi.useFakeTimers()
  const recording = await startRecording()
  await vi.advanceTimersByTimeAsync(LONGEST_SECONDS * 1000 - 1)
  expect(recorders[0]?.state).toBe('recording')
  await vi.advanceTimersByTimeAsync(1)
  expect(await recording.done).not.toBeNull()
  expect(track.stop).toHaveBeenCalledOnce()
})

it('throws a cancelled recording away without decoding it', async () => {
  const recording = await startRecording()
  recording.cancel()
  expect(await recording.done).toBeNull()
  expect(decode).not.toHaveBeenCalled()
  expect(track.stop).toHaveBeenCalledOnce()
})

it.each([
  ['NotAllowedError', 'mic_denied'],
  ['NotFoundError', 'mic_missing'],
  ['NotReadableError', 'mic_failed'],
])('turns %s into something a student can act on', async (name, code) => {
  allow(() => Promise.reject(new DOMException('no', name)))
  await expect(startRecording()).rejects.toMatchObject({ code })
})

it('lets go of the microphone when recording or decoding fails', async () => {
  const broken = await startRecording()
  recorders[0]?.onerror?.()
  await expect(broken.done).rejects.toMatchObject({ code: 'mic_failed' })
  expect(track.stop).toHaveBeenCalledTimes(1)

  decode.mockRejectedValue(new Error('cannot decode'))
  const unreadable = await startRecording()
  unreadable.stop()
  await expect(unreadable.done).rejects.toMatchObject({ code: 'bad_audio' })
  expect(track.stop).toHaveBeenCalledTimes(2)
})

it('knows when the browser cannot record', () => {
  expect(canRecord()).toBe(true)
  Reflect.deleteProperty(navigator, 'mediaDevices')
  expect(canRecord()).toBe(false)
})
