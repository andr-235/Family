import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import type { ChatAttachmentRef, ChatPhoto } from '../api/chat'
import { HttpError } from '../api/client'
import { cancelPhotoUpload, uploadPhoto, type UploadedPhoto } from '../api/photos'
import { validatePhotoFiles } from '../utils/photoFiles'

type LocalPhoto = {
  key: string
  file: File
  url: string
  progress?: number
  uploaded?: UploadedPhoto
  error?: string
}

type DraftPhoto = LocalPhoto | { key: string; stored: ChatPhoto }

function discard(token: string, photoId: string) {
  // If offline, the server still expires unattached files.
  void cancelPhotoUpload(token, photoId).catch(() => undefined)
}

function release(token: string, photo: DraftPhoto, cancel: boolean) {
  if (!('file' in photo)) return
  if (cancel && photo.uploaded) discard(token, photo.uploaded.photo_id)
  URL.revokeObjectURL(photo.url)
}

function uploadError(error: unknown) {
  if (error instanceof HttpError) {
    if (error.status === 413) return 'Размер фото больше 20 МБ.'
    if (error.status === 415) return 'Формат фото не поддерживается.'
    if (error.status === 429) return 'Слишком много незавершённых загрузок.'
  }
  return 'Не удалось загрузить фото.'
}

export function useChatPhotos(token: string) {
  const [photos, setPhotos] = useState<DraftPhoto[]>([])
  const entries = useRef<DraftPhoto[]>([])
  const requests = useRef(new Set<string>())

  function setEntries(items: DraftPhoto[]) {
    entries.current = items
    setPhotos(items)
  }

  useEffect(
    () => () => {
      for (const photo of entries.current) release(token, photo, true)
      entries.current = []
    },
    [token],
  )

  function patch(key: string, changes: Partial<LocalPhoto>) {
    if (!entries.current.some((row) => row.key === key)) return
    setEntries(
      entries.current.map((row) =>
        row.key === key && 'file' in row ? { ...row, ...changes } : row,
      ),
    )
  }

  async function upload(row: LocalPhoto) {
    if (requests.current.has(row.key)) return
    requests.current.add(row.key)
    patch(row.key, { progress: undefined, error: undefined })
    try {
      const uploaded = await uploadPhoto(token, row.file, undefined, (loaded, total) => {
        if (total) patch(row.key, { progress: Math.round((100 * loaded) / total) })
      })
      // A file removed mid-upload still needs its server ID to release the slot.
      if (entries.current.some(({ key }) => key === row.key)) {
        patch(row.key, { uploaded, progress: undefined })
      } else {
        discard(token, uploaded.photo_id)
      }
    } catch (error) {
      patch(row.key, { error: uploadError(error), progress: undefined })
    } finally {
      requests.current.delete(row.key)
    }
  }

  function add(files: File[]) {
    if (!files.length) return
    const error = validatePhotoFiles(files, entries.current.length)
    if (error) {
      toast.error(error)
      return
    }
    const rows = files.map((file) => ({
      key: crypto.randomUUID(),
      file,
      url: URL.createObjectURL(file),
    }))
    setEntries([...entries.current, ...rows])
    rows.forEach((row) => void upload(row))
  }

  function remove(key: string) {
    const row = entries.current.find((item) => item.key === key)
    if (!row) return
    release(token, row, true)
    setEntries(entries.current.filter((item) => item.key !== key))
  }

  function retry(key: string) {
    const row = entries.current.find((item) => item.key === key)
    if (row && 'file' in row && row.error) void upload(row)
  }

  function reset(stored: ChatPhoto[] = [], cancel = true) {
    entries.current.forEach((photo) => release(token, photo, cancel))
    setEntries(stored.map((item) => ({ key: item.id, stored: item })))
  }

  function markUnavailable(ids: string[]) {
    for (const row of entries.current) {
      if ('file' in row && row.uploaded && ids.includes(row.uploaded.photo_id)) {
        patch(row.key, { uploaded: undefined, error: 'Фото больше недоступно. Загрузи ещё раз.' })
      }
    }
  }

  function attachments(): ChatAttachmentRef[] | null {
    if (entries.current.some((row) => 'file' in row && !row.uploaded)) return null
    const expired = entries.current.filter(
      (row) => 'file' in row && row.uploaded && Date.parse(row.uploaded.expires_at) <= Date.now(),
    )
    if (expired.length) {
      expired.forEach(({ key }) =>
        patch(key, { uploaded: undefined, error: 'Срок загрузки истёк.' }),
      )
      return null
    }
    const refs: ChatAttachmentRef[] = []
    for (const row of entries.current) {
      const id = 'stored' in row ? row.stored.id : row.uploaded?.photo_id
      if (!id) return null
      refs.push({ type: 'photo', id })
    }
    return refs
  }

  return { photos, add, remove, retry, reset, attachments, markUnavailable }
}
