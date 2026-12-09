import { useEffect, useState } from 'react'
import { getFavoritePosts } from '../api/favorites'
import { getMemories } from '../api/memories'
import { getPosts } from '../api/posts'
import type { Post } from '../api/posts'

export function usePostPages(token: string, { refreshOnReturn = false, pinFirst = false, archive = false, archiveMonth = '', memoriesDay = '', favorites = false } = {}) {
  const [offset, setOffset] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [posts, setPosts] = useState<Post[]>([])
  const [nextOffset, setNextOffset] = useState<number | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')

  useEffect(() => {
    const controller = new AbortController()
    let loaded = false
    let refresh: AbortController | undefined
    const loadPage = (pageOffset: number, signal: AbortSignal) => {
      if (favorites) return getFavoritePosts(token, pageOffset, signal)
      if (memoriesDay) return getMemories(token, memoriesDay, pageOffset, signal)
      return getPosts(token, pageOffset, signal, { pinFirst, archive, archiveMonth })
    }

    void loadPage(offset, controller.signal).then(({ items, limit, offset: pageOffset }) => {
      if (controller.signal.aborted) return
      setPosts((previous) => {
        const byId = new Map((offset ? previous : []).map((post) => [post.id, post]))
        for (const post of items) byId.set(post.id, post)
        return [...byId.values()]
      })
      setNextOffset(items.length === limit ? pageOffset + items.length : null)
      loaded = true
      setStatus('ready')
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('error')
    })

    async function refreshPages(signal: AbortSignal) {
      const byId = new Map<string, Post>()
      let next: number | null = 0
      while (next !== null && next <= offset) {
        const { items, limit, offset: pageOffset } = await loadPage(next, signal)
        if (signal.aborted) return
        for (const post of items) byId.set(post.id, post)
        next = items.length === limit ? pageOffset + items.length : null
      }
      setPosts([...byId.values()])
      setNextOffset(next)
    }

    function onVisibilityChange() {
      if (document.visibilityState !== 'visible') {
        refresh?.abort()
        refresh = undefined
      } else if (loaded && !refresh) {
        const current = new AbortController()
        refresh = current
        // Keep the current feed if refreshing fails.
        void refreshPages(current.signal).catch(() => undefined).finally(() => {
          if (refresh === current) refresh = undefined
        })
      }
    }

    if (refreshOnReturn) document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      controller.abort()
      refresh?.abort()
      if (refreshOnReturn) document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [token, offset, attempt, refreshOnReturn, pinFirst, archive, archiveMonth, memoriesDay, favorites])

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
