import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { createPost, updatePost } from '../api/posts'
import type { Post } from '../api/posts'
import { readPostDraft, savePostDraft } from '../storage/postDraft'

export const photoLimit = 10
const photoTypes = ['image/jpeg', 'image/png', 'image/webp']

export function isHeif(file: File) {
  return ['image/heic', 'image/heif'].includes(file.type) || /\.(heic|heif)$/i.test(file.name)
}
type Preview = { file: File; url: string }
type DraftPhoto = Preview | { id: string }
type DraftVideo = File | { id: string } | null
type UploadState = number | 'unknown' | 'processing' | null

export function useNewPost(token: string, accountId: string, onPublished: (post?: Post) => void, post?: Post) {
  const [photos, setPhotos] = useState<DraftPhoto[]>(() => post?.photos.map(({ id }) => ({ id })) ?? [])
  const [video, setVideo] = useState<DraftVideo>(post?.video ?? null)
  const [text, setText] = useState(post?.text ?? '')
  const [eventDate, setEventDate] = useState(post?.event_date ?? '')
  const [busy, setBusy] = useState(false)
  const [upload, setUpload] = useState<UploadState>(null)
  const [submitError, setSubmitError] = useState<{ message: string; retryable: boolean } | null>(null)
  const [loadingDraft, setLoadingDraft] = useState(!post)
  const [draftStatus, setDraftStatus] = useState<'saving' | 'saved' | 'unavailable'>('saving')
  const latestSave = useRef(0)
  const previews = useRef(new Set<string>())
  const request = useRef<AbortController | null>(null)

  useEffect(() => {
    const urls = previews.current
    return () => {
      request.current?.abort()
      for (const url of urls) URL.revokeObjectURL(url)
      urls.clear()
    }
  }, [])

  useEffect(() => {
    if (post) return
    let cancelled = false
    void readPostDraft(accountId).then(({ draft, available }) => {
      if (cancelled) return
      if (draft) {
        setVideo(draft.video ?? null)
        setText(draft.text)
        setEventDate(draft.eventDate ?? '')
        setPhotos(draft.files.map((file) => {
          const url = URL.createObjectURL(file)
          previews.current.add(url)
          return { file, url }
        }))
      }
      setDraftStatus(available ? 'saved' : 'unavailable')
      setLoadingDraft(false)
    })
    return () => { cancelled = true }
  }, [accountId, post])

  function saveDraft(nextText: string, nextPhotos: DraftPhoto[], nextDate = eventDate, nextVideo = video) {
    if (post) return
    const version = ++latestSave.current
    const files = nextPhotos.flatMap((photo) => 'file' in photo ? [photo.file] : [])
    setDraftStatus('saving')
    const draft = nextText || files.length || nextDate || nextVideo
      ? { text: nextText, files, eventDate: nextDate, video: nextVideo instanceof File ? nextVideo : undefined }
      : null
    void savePostDraft(accountId, draft)
      .then((saved) => {
        if (version === latestSave.current) setDraftStatus(saved ? 'saved' : 'unavailable')
      })
  }

  function discardDraft() {
    if (post || loadingDraft || request.current) return
    for (const url of previews.current) URL.revokeObjectURL(url)
    previews.current.clear()
    setPhotos([])
    setText('')
    setEventDate('')
    setVideo(null)
    saveDraft('', [], '', null)
  }

  function chooseVideo(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0]
    event.currentTarget.value = ''
    if (!file || loadingDraft || request.current) return
    if (file.size > 20_000_000) {
      toast.error('Размер видео не должен превышать 20 МБ.')
      return
    }
    if (!/\.(mp4|webm)$/i.test(file.name) && !['video/mp4', 'video/webm'].includes(file.type)) {
      toast.error('Выбери видео MP4 или WebM.')
      return
    }
    setVideo(file)
    saveDraft(text, photos, eventDate, file)
  }

  function removeVideo() {
    if (loadingDraft || request.current) return
    setVideo(null)
    saveDraft(text, photos, eventDate, null)
  }

  function addPhotos(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.currentTarget.files ?? [])
    event.currentTarget.value = ''
    if (!files.length || loadingDraft || request.current) return

    if (photos.length + files.length > photoLimit) {
      toast.error('К записи можно добавить до 10 фото.')
      return
    }
    if (files.some((file) => file.size > 20_000_000)) {
      toast.error('Размер каждого фото не должен превышать 20 МБ.')
      return
    }
    if (files.some((file) => file.type && !photoTypes.includes(file.type) && !isHeif(file))) {
      toast.error('Можно загрузить JPEG, PNG, WebP или HEIC/HEIF.')
      return
    }
    const added = files.map((file) => {
      const url = URL.createObjectURL(file)
      previews.current.add(url)
      return { file, url }
    })
    const nextPhotos = [...photos, ...added]
    setPhotos(nextPhotos)
    saveDraft(text, nextPhotos)
  }

  function removePhoto(index: number) {
    if (request.current) return
    const photo = photos[index]
    if (!photo) return
    if ('url' in photo) {
      URL.revokeObjectURL(photo.url)
      previews.current.delete(photo.url)
    }
    const nextPhotos = photos.filter((_, position) => position !== index)
    setPhotos(nextPhotos)
    saveDraft(text, nextPhotos)
  }

  function movePhoto(index: number, direction: -1 | 1) {
    if (request.current) return
    const target = index + direction
    if (target < 0 || target >= photos.length) return
    const ordered = [...photos]
    const [photo] = ordered.splice(index, 1)
    ordered.splice(target, 0, photo)
    setPhotos(ordered)
    saveDraft(text, ordered)
  }

  function changeText(event: ChangeEvent<HTMLTextAreaElement>) {
    if (loadingDraft || request.current) return
    const value = event.currentTarget.value
    setText(value)
    saveDraft(value, photos)
  }

  function changeEventDate(value: string) {
    if (loadingDraft || request.current) return
    setEventDate(value)
    saveDraft(text, photos, value)
  }

  const trimmedText = text.trim()
  const changedText = trimmedText !== (post?.text ?? '')
  const changedDate = eventDate !== (post?.event_date ?? '')
  const changedPhotos = Boolean(post && (
    photos.length !== post.photos.length
    || photos.some((photo, index) => !('id' in photo) || photo.id !== post.photos[index]?.id)
  ))
  const changedVideo = video instanceof File || Boolean(post?.video && !video)
  const canPublish = Boolean((trimmedText || photos.length || video)
    && (!post || changedText || changedPhotos || changedDate || changedVideo))

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canPublish || loadingDraft || request.current) return
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setSubmitError(null)
    const uploadingVideo = video instanceof File ? video : undefined
    const hasUploads = Boolean(uploadingVideo || photos.some((photo) => 'file' in photo))
    setUpload(hasUploads ? 'unknown' : null)

    const onUploadProgress = hasUploads ? (loaded: number, total?: number) => {
      if (request.current !== controller || controller.signal.aborted || !total || total < 0) return
      setUpload((current) => current === 'processing' || loaded >= total
        ? 'processing'
        : Math.max(typeof current === 'number' ? current : 0, Math.floor(loaded / total * 100)))
    } : undefined

    try {
      let updated: Post | undefined
      if (post) {
        updated = await updatePost(
          token, post.id, changedText ? trimmedText : undefined,
          changedPhotos ? photos.map((photo) => 'file' in photo ? photo.file : photo) : undefined,
          controller.signal, changedDate ? eventDate : undefined, onUploadProgress,
          changedVideo ? uploadingVideo ?? null : undefined,
        )
      } else {
        const files = photos.flatMap((photo) => 'file' in photo ? [photo.file] : [])
        await createPost(token, trimmedText, files, controller.signal, eventDate, onUploadProgress, uploadingVideo)
        if (!(await savePostDraft(accountId, null))) {
          toast.warning('Запись опубликована, но не удалось удалить сохранённый черновик.')
        }
      }
      if (controller.signal.aborted) return
      toast.success(post ? 'Изменения сохранены.' : 'Запись опубликована.')
      onPublished(updated)
    } catch (error) {
      if (controller.signal.aborted) return
      const status = error instanceof HttpError ? error.status : undefined
      const retryable = status === undefined || status === 408 || status === 429 || status >= 500
      const message = status === 413 ? 'Максимум 20 МБ на файл.'
        : status === 415 ? 'Фото или видео повреждено либо формат не поддерживается.'
        : uploadingVideo && status === 422 ? 'Проверь, что видео длится не больше 30 секунд.'
        : post && status === 404 ? 'Эта запись больше недоступна.'
        : post && status === 403 ? 'Эту запись может изменить только автор.'
        : post ? 'Не удалось сохранить изменения. Выбранные фото остались.'
        : 'Не удалось опубликовать запись. Черновик не очищен.'
      setSubmitError({ message, retryable })
    } finally {
      if (!controller.signal.aborted) {
        setBusy(false)
        setUpload(null)
      }
      request.current = null
    }
  }

  return {
    photos, video, chooseVideo, removeVideo, text, eventDate, changeEventDate, busy: busy || loadingDraft, canPublish,
    draftStatus, loadingDraft, discardDraft, upload, submitError,
    addPhotos, removePhoto, movePhoto, changeText, publish,
  }
}
