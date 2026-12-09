import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { updateAlbum } from '../api/albums'
import { HttpError } from '../api/client'
import { postPhotos } from '../api/posts'
import { useAlbumPosts } from './useAlbums'

const dateTime = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeStyle: 'short' })

export function useAlbumCover(albumId: string, token: string, onSaved: () => void) {
  const pending = useRef<AbortController | null>(null)
  const { page, goTo, retry, refresh } = useAlbumPosts(token, albumId)
  const [chosenCover, setChosenCover] = useState<string | null | undefined>(undefined)
  const [saving, setSaving] = useState(false)

  useEffect(() => () => pending.current?.abort(), [])
  const choices =
    page && page !== 'error'
      ? page.items.flatMap((post) =>
          postPhotos(post).map((photo) => ({
            id: photo.id,
            label: `${post.text?.trim()?.slice(0, 60) || dateTime.format(new Date(post.created_at))} · фото ${photo.position}`,
          })),
        )
      : []

  async function save() {
    if (pending.current || chosenCover === undefined) return
    const controller = new AbortController()
    pending.current = controller
    setSaving(true)
    try {
      await updateAlbum(token, albumId, { cover_photo_id: chosenCover }, controller.signal)
      if (!controller.signal.aborted) {
        onSaved()
      }
    } catch (reason) {
      if (!controller.signal.aborted) {
        if (reason instanceof HttpError && reason.status === 404) {
          toast.error('Это фото больше не в альбоме.')
          setChosenCover(undefined)
          refresh()
        } else {
          toast.error('Не удалось сохранить изменения.')
        }
      }
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setSaving(false)
    }
  }

  return { page, choices, chosenCover, setChosenCover, saving, goTo, retry, save }
}
