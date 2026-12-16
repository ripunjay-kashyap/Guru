import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// jsdom has no layout and no native dialogs.
Element.prototype.scrollIntoView = () => undefined
HTMLDialogElement.prototype.showModal = function () {
  this.open = true
}
HTMLDialogElement.prototype.close = function () {
  this.open = false
  this.dispatchEvent(new Event('close'))
}
Element.prototype.getAnimations = () => []
window.scrollTo = () => undefined
window.innerWidth = 1440

afterEach(() => {
  cleanup()
  localStorage.clear()
  window.innerWidth = 1440
})
