import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { createPost } from '../api/posts'

export const photoLimit = 10
const photoTypes = ['image/jpeg', 'image/png', 'image/webp']
type Preview = { file: File; url: string }

export function useNewPost(token: string, onPublished: () => void) {
  const [photos, setPhotos] = useState<Preview[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const previews = useRef<Preview[]>([])
  const request = useRef<AbortController | null>(null)

  useEffect(() => () => {
    request.current?.abort()
    for (const { url } of previews.current) URL.revokeObjectURL(url)
    previews.current = []
  }, [])

  function addPhotos(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.currentTarget.files ?? [])
    event.currentTarget.value = ''
    if (!files.length || request.current) return

    if (previews.current.length + files.length > photoLimit) {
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
    previews.current = [...previews.current, ...files.map((file) => ({ file, url: URL.createObjectURL(file) }))]
    setPhotos(previews.current)
  }

  function removePhoto(url: string) {
    if (request.current) return
    URL.revokeObjectURL(url)
    previews.current = previews.current.filter((photo) => photo.url !== url)
    setPhotos(previews.current)
  }

  function changeText(event: ChangeEvent<HTMLTextAreaElement>) {
    setText(event.currentTarget.value)
  }

  const canPublish = Boolean(text.trim() || photos.length)

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canPublish || request.current) return
    const controller = new AbortController()
    request.current = controller
    setBusy(true)

    try {
      await createPost(token, text.trim(), photos.map(({ file }) => file), controller.signal)
      if (controller.signal.aborted) return
      toast.success('Запись опубликована.')
      onPublished()
    } catch (error) {
      if (controller.signal.aborted) return
      const status = error instanceof HttpError ? error.status : undefined
      if (status === 413) toast.error('Фото слишком большое. Максимум 20 МБ на файл.')
      else if (status === 415) toast.error('Формат фото не поддерживается.')
      else toast.error('Не удалось опубликовать запись. Черновик сохранён на экране.')
    } finally {
      if (!controller.signal.aborted) setBusy(false)
      request.current = null
    }
  }

  return { photos, text, busy, canPublish, addPhotos, removePhoto, changeText, publish }
}
