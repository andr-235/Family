import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { deletePost, getPosts } from '../api/posts'
import type { Post } from '../api/posts'

type Feed = { posts: Post[]; nextOffset: number | null; failed: boolean }

export function useFeed(token: string) {
  const [offset, setOffset] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [feed, setFeed] = useState<Feed | null>(null)
  const [loading, setLoading] = useState(true)

  const [deletingId, setDeletingId] = useState<string | null>(null)
  const deletion = useRef<AbortController | null>(null)

  useEffect(() => () => deletion.current?.abort(), [])

  useEffect(() => {
    const controller = new AbortController()
    void getPosts(token, offset, controller.signal).then(({ items, limit, offset: pageOffset }) => {
      if (controller.signal.aborted) return
      setFeed((previous) => ({
        posts: [...(offset ? previous?.posts ?? [] : []), ...items],
        nextOffset: items.length === limit ? pageOffset + items.length : null,
        failed: false,
      }))
    }).catch(() => {
      if (controller.signal.aborted) return
      setFeed((previous) => ({ posts: previous?.posts ?? [], nextOffset: null, failed: true }))
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [token, offset, attempt])

  function showMore() {
    if (loading || feed?.nextOffset == null) return
    setLoading(true)
    setOffset(feed.nextOffset)
  }

  function retry() {
    if (loading) return
    setLoading(true)
    setAttempt((value) => value + 1)
  }

  async function remove(postId: string) {
    if (deletion.current) return
    const controller = new AbortController()
    deletion.current = controller
    setDeletingId(postId)
    try {
      await deletePost(token, postId, controller.signal)
      if (controller.signal.aborted) return
      setFeed(null)
      setLoading(true)
      setOffset(0)
      setAttempt((value) => value + 1)
      toast.success('Запись удалена. Её можно восстановить в профиле.')
    } catch (error) {
      if (controller.signal.aborted) return
      toast.error(error instanceof HttpError && error.status === 403
        ? 'Удалить запись может только её автор.'
        : 'Не удалось удалить запись. Попробуй ещё раз.')
    } finally {
      deletion.current = null
      if (!controller.signal.aborted) setDeletingId(null)
    }
  }

  return { feed, loading, showMore, retry, remove, deletingId }
}
