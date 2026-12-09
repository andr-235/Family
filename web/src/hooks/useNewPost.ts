import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { createPost, updatePost } from '../api/posts'
import type { Post } from '../api/posts'
import { readPostDraft, savePostDraft } from '../storage/postDraft'

export const photoLimit = 10
const photoTypes = ['image/jpeg', 'image/png', 'image/webp']
type Preview = { file: File; url: string }
type DraftPhoto = Preview | { id: string }

export function useNewPost(token: string, accountId: string, onPublished: () => void, post?: Post) {
  const [photos, setPhotos] = useState<DraftPhoto[]>(() => post?.photos.map(({ id }) => ({ id })) ?? [])
  const [text, setText] = useState(post?.text ?? '')
  const [eventDate, setEventDate] = useState(post?.event_date ?? '')
  const [busy, setBusy] = useState(false)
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

  function saveDraft(nextText: string, nextPhotos: DraftPhoto[], nextDate = eventDate) {
    if (post) return
    const version = ++latestSave.current
    const files = nextPhotos.flatMap((photo) => 'file' in photo ? [photo.file] : [])
    setDraftStatus('saving')
    const draft = nextText || files.length || nextDate ? { text: nextText, files, eventDate: nextDate } : null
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
    saveDraft('', [], '')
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
    if (files.some((file) => file.type && !photoTypes.includes(file.type))) {
      toast.error('Можно загрузить только JPEG, PNG или WebP.')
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
  const canPublish = Boolean((trimmedText || photos.length) && (!post || changedText || changedPhotos || changedDate))

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canPublish || loadingDraft || request.current) return
    const controller = new AbortController()
    request.current = controller
    setBusy(true)

    try {
      if (post) {
        await updatePost(
          token, post.id, changedText ? trimmedText : undefined,
          changedPhotos ? photos.map((photo) => 'file' in photo ? photo.file : photo) : undefined,
          controller.signal, changedDate ? eventDate : undefined,
        )
      } else {
        const files = photos.flatMap((photo) => 'file' in photo ? [photo.file] : [])
        await createPost(token, trimmedText, files, controller.signal, eventDate)
        if (!(await savePostDraft(accountId, null))) {
          toast.warning('Запись опубликована, но не удалось удалить сохранённый черновик.')
        }
      }
      if (controller.signal.aborted) return
      toast.success(post ? 'Изменения сохранены.' : 'Запись опубликована.')
      onPublished()
    } catch (error) {
      if (controller.signal.aborted) return
      const status = error instanceof HttpError ? error.status : undefined
      if (status === 413) toast.error('Фото слишком большое. Максимум 20 МБ на файл.')
      else if (status === 415) toast.error('Формат фото не поддерживается.')
      else if (post && status === 404) toast.error('Эта запись больше недоступна.')
      else if (post && status === 403) toast.error('Эту запись может изменить только автор.')
      else toast.error(post ? 'Не удалось сохранить изменения. Черновик остался на экране.' : 'Не удалось опубликовать запись. Черновик не очищен.')
    } finally {
      if (!controller.signal.aborted) setBusy(false)
      request.current = null
    }
  }

  return {
    photos, text, eventDate, changeEventDate, busy: busy || loadingDraft, canPublish,
    draftStatus, loadingDraft, discardDraft,
    addPhotos, removePhoto, movePhoto, changeText, publish,
  }
}
