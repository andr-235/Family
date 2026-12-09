import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { addAlbumPosts, getAlbumCandidates, getAlbumPosts, setAlbumCover } from '../api/albums'
import type { AlbumCandidate } from '../api/albums'
import { HttpError } from '../api/client'

export type AlbumChoice = { id: string; label: string; cover?: { post_id: string; photo_id: string }; note?: string }
const dateTime = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeStyle: 'short' })

function asPostChoice(post: AlbumCandidate, albumId: string): AlbumChoice {
  const title = post.text?.trim()?.slice(0, 100) || 'Запись с фото'
  return {
    id: post.id, label: `${title} · ${dateTime.format(new Date(post.created_at))}`,
    cover: post.cover ?? undefined,
    note: post.album?.id === albumId ? 'Уже здесь' : post.album ? `В альбоме «${post.album.name}»` : undefined,
  }
}

export function useAlbumContents(albumId: string, token: string, mode: 'add' | 'cover', onSaved: () => void) {
  const pending = useRef<AbortController | null>(null)
  const [offset, setOffset] = useState<number | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [page, setPage] = useState<{ choices: AlbumChoice[]; next_offset: number | null; previous_offset: number | null } | 'error' | null>(null)
  const [chosenCover, setChosenCover] = useState<string | null | undefined>(undefined)
  const [postIds, setPostIds] = useState<string[]>([])
  const [saving, setSaving] = useState(false)

  useEffect(() => () => pending.current?.abort(), [])
  useEffect(() => {
    const controller = new AbortController()
    const result = mode === 'add'
      ? getAlbumCandidates(token, albumId, offset, controller.signal).then(({ items, next_offset, previous_offset }) => ({
        choices: items.map((item) => asPostChoice(item, albumId)), next_offset, previous_offset,
      }))
      : getAlbumPosts(token, albumId, offset, controller.signal).then(({ items, next_offset, previous_offset }) => ({
        choices: items.flatMap((post) => post.photos.map((photo) => ({
          id: photo.id, label: `${post.text?.trim()?.slice(0, 60) || dateTime.format(new Date(post.created_at))} · фото ${photo.position}`,
          cover: { post_id: post.id, photo_id: photo.id },
        }))), next_offset, previous_offset,
      }))
    void result.then((data) => {
      if (!controller.signal.aborted) setPage(data)
    }).catch(() => {
      if (!controller.signal.aborted) setPage('error')
    })
    return () => controller.abort()
  }, [token, albumId, offset, mode, attempt])

  function show(next: number | null) {
    if (typeof next !== 'number') return
    setPage(null)
    setOffset(next)
  }

  async function save() {
    if (pending.current || (mode === 'cover' ? chosenCover === undefined : !postIds.length)) return
    const controller = new AbortController()
    pending.current = controller
    setSaving(true)
    try {
      if (mode === 'cover') await setAlbumCover(token, albumId, chosenCover ?? null, controller.signal)
      else await addAlbumPosts(token, albumId, postIds, controller.signal)
      if (!controller.signal.aborted) {
        onSaved()
      }
    } catch (reason) {
      if (!controller.signal.aborted) {
        if (reason instanceof HttpError && [404, 409].includes(reason.status ?? 0)) {
          toast.error(mode === 'cover' ? 'Это фото больше не в альбоме.' : 'Список изменился. Выбери записи ещё раз.')
          setPostIds([])
          setChosenCover(undefined)
          setAttempt((value) => value + 1)
        } else {
          toast.error('Не удалось сохранить изменения.')
        }
      }
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setSaving(false)
    }
  }

  return { setAttempt, page, setPage, chosenCover, setChosenCover, postIds, setPostIds, saving, show, save }
}
