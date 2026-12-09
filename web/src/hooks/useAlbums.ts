import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { createAlbum, getAlbumPosts, listAlbums } from '../api/albums'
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

  async function add() {
    if (!Array.isArray(result) || !name.trim() || pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setSaving(true)
    try {
      const album = await createAlbum(token, name.trim(), controller.signal)
      if (controller.signal.aborted) return
      setResult([...result, album])
      setName('')
    } catch {
      if (!controller.signal.aborted) toast.error('Не удалось создать альбом.')
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setSaving(false)
    }
  }

  return { result, name, setName, saving, add, retry: () => { setResult(null); setAttempt(attempt + 1) } }
}

export function useAlbumPosts(token: string, albumId: string) {
  const [offset, setOffset] = useState(0)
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
    page, offset,
    previous: () => { if (page && page !== 'error') show(Math.max(0, offset - page.limit)) },
    next: () => { if (page && page !== 'error') show(offset + page.limit) },
    retry: () => { setPage(null); setAttempt(attempt + 1) },
  }
}
