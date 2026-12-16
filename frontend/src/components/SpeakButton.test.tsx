import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import { api, ApiError } from '../lib/api'
import { LanguageProvider } from '../lib/language'
import * as recorder from '../lib/recorder'
import { SpeakButton } from './SpeakButton'

const wav = new Blob(['sound'], { type: 'audio/wav' })
let finish: (audio: Blob | null) => void
let breakOff: (error: unknown) => void
const recording = { done: Promise.resolve<Blob | null>(null), stop: vi.fn(() => finish(wav)), cancel: vi.fn(() => finish(null)) }

beforeEach(() => {
  vi.restoreAllMocks()
  recording.stop.mockClear()
  recording.cancel.mockClear()
  recording.done = new Promise((resolve, reject) => {
    finish = resolve
    breakOff = reject
  })
  vi.spyOn(recorder, 'canRecord').mockReturnValue(true)
  vi.spyOn(recorder, 'startRecording').mockResolvedValue(recording)
})

/** Runs something that settles a promise, and lets the component react to it. */
const settle = (run: () => void) =>
  act(() => {
    run()
    return Promise.resolve()
  })

function open(disabled = false) {
  const onText = vi.fn()
  const view = render(
    <QueryClientProvider client={new QueryClient()}>
      <LanguageProvider>
        <SpeakButton onText={onText} disabled={disabled} />
      </LanguageProvider>
    </QueryClientProvider>,
  )
  return { onText, user: userEvent.setup(), ...view }
}

it('records, then hands over the text without sending anything else', async () => {
  let answer: (value: { text: string }) => void = () => undefined
  const transcribe = vi.spyOn(api, 'transcribe').mockReturnValue(new Promise((resolve) => (answer = resolve)))
  const { onText, user } = open()
  await user.click(screen.getByRole('button', { name: 'Speak' }))
  expect(screen.getByRole('status')).toHaveTextContent('Recording. Press Stop when you have finished.')
  expect(screen.getByText('0:00')).toBeInTheDocument()

  const stop = screen.getByRole('button', { name: 'Stop' })
  await user.click(stop)
  expect(recording.stop).toHaveBeenCalledOnce()
  const writing = await screen.findByRole('button', { name: 'Writing it down' })
  expect(writing).toHaveFocus()
  expect(writing).toHaveAttribute('aria-disabled', 'true')
  await user.click(writing)
  expect(recorder.startRecording).toHaveBeenCalledOnce()

  await settle(() => answer({ text: 'the sign changes' }))
  expect(onText).toHaveBeenCalledExactlyOnceWith('the sign changes')
  expect(transcribe).toHaveBeenCalledExactlyOnceWith(wav, 'en')
  expect(screen.getByRole('button', { name: 'Speak' })).toBeEnabled()
})

it('works from the keyboard', async () => {
  vi.spyOn(api, 'transcribe').mockResolvedValue({ text: 'ok' })
  const { onText, user } = open()
  await user.tab()
  await user.keyboard('{Enter}')
  expect(screen.getByRole('button', { name: 'Stop' })).toHaveFocus()
  await user.keyboard(' ')
  await vi.waitFor(() => expect(onText).toHaveBeenCalledWith('ok'))
})

it.each([
  ['mic_denied', 'The microphone is blocked.'],
  ['mic_missing', 'No microphone was found.'],
  ['mic_failed', 'This browser could not record.'],
])('explains %s and lets the student try again', async (code, message) => {
  vi.spyOn(recorder, 'startRecording').mockRejectedValue(new ApiError(0, code))
  const { onText, user } = open()
  await user.click(screen.getByRole('button', { name: 'Speak' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  expect(screen.getByRole('button', { name: 'Speak' })).toBeEnabled()
  expect(onText).not.toHaveBeenCalled()
})

it('says when nothing was heard, and clears that on the next try', async () => {
  vi.spyOn(api, 'transcribe').mockRejectedValue(new ApiError(422, 'nothing_heard'))
  const { onText, user } = open()
  await user.click(screen.getByRole('button', { name: 'Speak' }))
  await user.click(screen.getByRole('button', { name: 'Stop' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('No speech could be heard.')
  expect(onText).not.toHaveBeenCalled()
  recording.done = new Promise(() => undefined)
  await user.click(screen.getByRole('button', { name: 'Speak' }))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('explains a recording that broke off', async () => {
  const { user } = open()
  await user.click(screen.getByRole('button', { name: 'Speak' }))
  await settle(() => breakOff(new ApiError(0, 'bad_audio')))
  expect(await screen.findByRole('alert')).toHaveTextContent('That recording could not be used.')
})

it('lets go of the microphone when the student leaves', async () => {
  const transcribe = vi.spyOn(api, 'transcribe')
  const { onText, user, unmount } = open()
  await user.click(screen.getByRole('button', { name: 'Speak' }))
  unmount()
  await settle(() => undefined)
  expect(recording.cancel).toHaveBeenCalledOnce()
  expect(transcribe).not.toHaveBeenCalled()
  expect(onText).not.toHaveBeenCalled()
})

it('lets go of a microphone that was only allowed after the student left', async () => {
  let allow: (value: typeof recording) => void = () => undefined
  vi.spyOn(recorder, 'startRecording').mockReturnValue(new Promise((resolve) => (allow = resolve)))
  const { user, unmount } = open()
  await user.click(screen.getByRole('button', { name: 'Speak' }))
  unmount()
  await settle(() => allow(recording))
  expect(recording.cancel).toHaveBeenCalledOnce()
})

it('is hidden when the browser cannot record, and can be disabled', () => {
  expect(open(true).getByRole('button', { name: 'Speak' })).toBeDisabled()
  vi.spyOn(recorder, 'canRecord').mockReturnValue(false)
  expect(open().container).toBeEmptyDOMElement()
})

it('speaks Hindi', async () => {
  localStorage.setItem('guru-language', 'hi')
  vi.spyOn(recorder, 'startRecording').mockRejectedValue(new ApiError(0, 'mic_denied'))
  const { user } = open()
  await user.click(screen.getByRole('button', { name: 'बोलें' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('माइक्रोफ़ोन बंद है।')
})
