import { useEffect, useState } from 'react'
import { getPosts } from '../api/posts'
import type { Post } from '../api/posts'

type Feed = { posts: Post[]; nextOffset: number | null; failed: boolean }

export function useFeed(token: string) {
  const [offset, setOffset] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [feed, setFeed] = useState<Feed | null>(null)
  const [loading, setLoading] = useState(true)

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

  return { feed, loading, showMore, retry }
}
