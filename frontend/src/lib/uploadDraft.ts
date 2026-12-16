export interface UploadDraft {
  file: File
  kind: 'pdf' | 'image'
  classroomId: string
  classroomName: string
  assignmentTitle?: string
  isSample?: boolean
}

let currentDraft: UploadDraft | null = null

export function setUploadDraft(draft: UploadDraft | null) {
  currentDraft = draft
}

export function getUploadDraft(): UploadDraft | null {
  return currentDraft
}

export function detectUploadKind(file: File): 'pdf' | 'image' | null {
  const type = file.type.toLowerCase()
  const name = file.name.toLowerCase()
  if (type === 'application/pdf' || name.endsWith('.pdf')) return 'pdf'
  if (type === 'image/jpeg' || type === 'image/png' || type === 'image/webp' || /\.(jpe?g|png|webp)$/.test(name)) {
    return 'image'
  }
  return null
}
