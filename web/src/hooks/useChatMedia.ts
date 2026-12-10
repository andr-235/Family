import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import type { ChatAttachment, ChatAttachmentRef } from '../api/chat'
import { HttpError } from '../api/client'
import { cancelPhotoUpload, uploadPhoto } from '../api/photos'
import { cancelVideoUpload, uploadVideo } from '../api/videos'
import { validatePhotoFiles } from '../utils/photoFiles'
import { validateVideoFile } from '../utils/videoFiles'

type Kind = ChatAttachmentRef['type']
type LocalMedia = {
  key: string
  kind: Kind
  file: File
  url: string
  progress?: number
  uploaded?: { id: string; expires_at: string }
  error?: string
}
type DraftMedia = LocalMedia | { key: string; kind: Kind; stored: ChatAttachment }

function discard(token: string, kind: Kind, id: string) {
  // If offline, the server still expires unattached files.
  const cancel = kind === 'photo' ? cancelPhotoUpload : cancelVideoUpload
  void cancel(token, id).catch(() => undefined)
}

function release(token: string, row: DraftMedia, cancel: boolean) {
  if (!('file' in row)) return
  if (cancel && row.uploaded) discard(token, row.kind, row.uploaded.id)
  URL.revokeObjectURL(row.url)
}

function uploadError(kind: Kind, error: unknown) {
  const name = kind === 'photo' ? 'фото' : 'видео'
  if (error instanceof HttpError) {
    if (error.status === 413) return `Размер ${name} больше 20 МБ.`
    if (error.status === 415) return `Формат ${name} не поддерживается.`
    if (error.status === 422 && kind === 'video') return 'Видео должно быть не длиннее 30 секунд.'
    if (error.status === 429) return 'Слишком много незавершённых загрузок.'
  }
  return `Не удалось загрузить ${name}.`
}

export function useChatMedia(token: string) {
  const [rows, setRows] = useState<DraftMedia[]>([])
  const entries = useRef<DraftMedia[]>([])
  const requests = useRef(new Set<string>())

  function setEntries(items: DraftMedia[]) {
    entries.current = items
    setRows(items)
  }

  useEffect(
    () => () => {
      entries.current.forEach((row) => release(token, row, true))
      entries.current = []
    },
    [token],
  )

  function patch(key: string, changes: Partial<LocalMedia>) {
    if (!entries.current.some((row) => row.key === key)) return
    setEntries(
      entries.current.map((row) =>
        row.key === key && 'file' in row ? { ...row, ...changes } : row,
      ),
    )
  }

  async function upload(row: LocalMedia) {
    if (requests.current.has(row.key)) return
    requests.current.add(row.key)
    patch(row.key, { progress: undefined, error: undefined })
    function progress(loaded: number, total?: number) {
      if (total) patch(row.key, { progress: Math.round((100 * loaded) / total) })
    }
    try {
      const result = await (row.kind === 'photo' ? uploadPhoto : uploadVideo)(
        token,
        row.file,
        undefined,
        progress,
      )
      const id = 'photo_id' in result ? result.photo_id : result.video_id
      const uploaded = { id, expires_at: result.expires_at }
      // A file removed mid-upload still needs its server ID to release the slot.
      if (entries.current.some(({ key }) => key === row.key)) {
        patch(row.key, { uploaded, progress: undefined })
      } else {
        discard(token, row.kind, id)
      }
    } catch (error) {
      patch(row.key, { error: uploadError(row.kind, error), progress: undefined })
    } finally {
      requests.current.delete(row.key)
    }
  }

  function add(files: File[], kind: Kind = 'photo') {
    const file = files[0]
    if (!file || entries.current.some((row) => row.kind !== kind)) return
    const error =
      kind === 'photo' ? validatePhotoFiles(files, entries.current.length) : validateVideoFile(file)
    if (error) {
      toast.error(error)
      return
    }
    if (kind === 'video') reset()
    const added = (kind === 'video' ? [file] : files).map((chosen) => ({
      key: crypto.randomUUID(),
      kind,
      file: chosen,
      url: URL.createObjectURL(chosen),
    }))
    setEntries([...entries.current, ...added])
    added.forEach((row) => void upload(row))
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

  function reset(stored: ChatAttachment[] = [], cancel = true) {
    entries.current.forEach((row) => release(token, row, cancel))
    setEntries(stored.map((item) => ({ key: item.id, kind: item.type, stored: item })))
  }

  function markUnavailable(ids: string[]) {
    for (const row of entries.current) {
      if ('file' in row && row.uploaded && ids.includes(row.uploaded.id)) {
        patch(row.key, { uploaded: undefined, error: 'Файл больше недоступен. Загрузи ещё раз.' })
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
      const id = 'stored' in row ? row.stored.id : row.uploaded?.id
      if (!id) return null
      refs.push({ type: row.kind, id })
    }
    return refs
  }

  return {
    photos: rows.filter(({ kind }) => kind === 'photo'),
    video: rows.find(({ kind }) => kind === 'video'),
    ready: rows.every((row) => 'stored' in row || row.uploaded),
    add,
    remove,
    retry,
    reset,
    attachments,
    markUnavailable,
  }
}
