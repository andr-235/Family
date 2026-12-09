import { useEffect, useState } from 'react'
import { getPosts } from '../api/posts'
import type { Post } from '../api/posts'

export function usePostPages(token: string) {
  const [offset, setOffset] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [posts, setPosts] = useState<Post[]>([])
  const [nextOffset, setNextOffset] = useState<number | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')

  useEffect(() => {
    const controller = new AbortController()

    void getPosts(token, offset, controller.signal).then(({ items, limit, offset: pageOffset }) => {
      if (controller.signal.aborted) return
      setPosts((previous) => {
        const byId = new Map((offset ? previous : []).map((post) => [post.id, post]))
        for (const post of items) byId.set(post.id, post)
        return [...byId.values()]
      })
      setNextOffset(items.length === limit ? pageOffset + items.length : null)
      setStatus('ready')
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('error')
    })

    return () => controller.abort()
  }, [token, offset, attempt])

  function showMore() {
    if (status !== 'ready' || nextOffset === null) return
    setStatus('loading')
    setOffset(nextOffset)
  }

  function retry() {
    if (status !== 'error') return
    setStatus('loading')
    setAttempt((value) => value + 1)
  }

  function reload() {
    setPosts([])
    setNextOffset(null)
    setStatus('loading')
    setOffset(0)
    setAttempt((value) => value + 1)
  }

  function replacePost(postId: string, post: Post | null) {
    setPosts((previous) => previous.flatMap((item) => item.id !== postId
      ? [item]
      : post ? [post] : []))
  }

  return { posts, status, hasMore: nextOffset !== null, showMore, retry, reload, replacePost }
}
