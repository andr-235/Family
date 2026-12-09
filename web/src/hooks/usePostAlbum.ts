import { useEffect, useRef, useState } from 'react'
import { listAlbums } from '../api/albums'
import { getPost, updatePostAlbum } from '../api/posts'
import type { Album } from '../api/albums'

type Content = { albums: Album[]; current: string }

export function usePostAlbum(
  token: string,
  postId: string,
  onSaved: (album: Album | undefined) => void,
) {
  const [data, setData] = useState<Content | 'error' | null>(null)
  const [choice, setChoice] = useState('')
  const [saving, setSaving] = useState(false)
  const [failedSave, setFailedSave] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const pending = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void Promise.all([
      listAlbums(token, controller.signal),
      getPost(token, postId, controller.signal),
    ])
      .then(([albums, post]) => {
        if (controller.signal.aborted) return
        const current = post.album_id ?? ''
        setData({ albums, current })
        setChoice(current)
      })
      .catch(() => {
        if (!controller.signal.aborted) setData('error')
      })
    return () => controller.abort()
  }, [token, postId, attempt])

  useEffect(() => () => pending.current?.abort(), [])

  async function save() {
    if (!data || data === 'error' || choice === data.current || pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setSaving(true)
    setFailedSave(false)
    try {
      const albumId = await updatePostAlbum(token, postId, choice || null, controller.signal)
      if (!controller.signal.aborted) onSaved(data.albums.find((album) => album.id === albumId))
    } catch {
      if (!controller.signal.aborted) setFailedSave(true)
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setSaving(false)
    }
  }

  return {
    data,
    choice,
    setChoice,
    saving,
    failedSave,
    save,
    retry: () => {
      setData(null)
      setAttempt(attempt + 1)
    },
  }
}
