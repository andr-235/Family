import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { createAlbum, deleteAlbum, getAlbumPosts, listAlbums, renameAlbum } from '../api/albums'
import type { Album } from '../api/albums'

export function useAlbums(token: string) {
  const [result, setResult] = useState<Album[] | 'error' | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [name, setName] = useState('')
  const [saving, setSaving] = useState(false)
  const pending = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void listAlbums(token, controller.signal).then((albums) => {
      if (!controller.signal.aborted) setResult(albums)
    }).catch(() => {
      if (!controller.signal.aborted) setResult('error')
    })
    return () => controller.abort()
  }, [token, attempt])

  useEffect(() => () => pending.current?.abort(), [])

  async function mutate(action: (signal: AbortSignal) => Promise<void>, message: string) {
    if (pending.current) return false
    const controller = new AbortController()
    pending.current = controller
    setSaving(true)
    try {
      await action(controller.signal)
      return !controller.signal.aborted
    } catch {
      if (!controller.signal.aborted) toast.error(message)
      return false
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setSaving(false)
    }
  }

  function add() {
    const title = name.trim()
    if (!Array.isArray(result) || !title) return
    return mutate(async (signal) => {
      const album = await createAlbum(token, title, signal)
      if (!signal.aborted) {
        setResult((current) => Array.isArray(current) ? [...current, album] : current)
        setName('')
      }
    }, 'Не удалось создать альбом.')
  }

  function rename(albumId: string, title: string) {
    return mutate(async (signal) => {
      const album = await renameAlbum(token, albumId, title, signal)
      if (!signal.aborted) setResult((current) => Array.isArray(current)
        ? current.map((item) => item.id === albumId ? { ...item, name: album.name } : item)
        : current)
    }, 'Не удалось переименовать альбом.')
  }

  function remove(albumId: string) {
    return mutate(async (signal) => {
      await deleteAlbum(token, albumId, signal)
      if (!signal.aborted) setResult((current) => Array.isArray(current)
        ? current.filter((item) => item.id !== albumId)
        : current)
    }, 'Не удалось удалить альбом.')
  }

  return { result, name, setName, saving, add, rename, remove, refresh: () => setAttempt((value) => value + 1), retry: () => { setResult(null); setAttempt(attempt + 1) } }
}

export function useAlbumPosts(token: string, albumId: string) {
  const [offset, setOffset] = useState<number | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [page, setPage] = useState<Awaited<ReturnType<typeof getAlbumPosts>> | 'error' | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void getAlbumPosts(token, albumId, offset, controller.signal).then((data) => {
      if (!controller.signal.aborted) setPage(data)
    }).catch(() => {
      if (!controller.signal.aborted) setPage('error')
    })
    return () => controller.abort()
  }, [token, albumId, offset, attempt])

  function show(next: number) {
    setPage(null)
    setOffset(next)
    window.scrollTo(0, 0)
  }

  return {
    page,
    previous: () => { if (page && page !== 'error' && typeof page.previous_offset === 'number') show(page.previous_offset) },
    next: () => { if (page && page !== 'error' && typeof page.next_offset === 'number') show(page.next_offset) },
    retry: () => { setPage(null); setAttempt(attempt + 1) },
  }
}
