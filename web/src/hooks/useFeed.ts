import { useEffect, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { deletePost, getPosts, markPostsSeen, setPostPin } from '../api/posts'
import type { Post } from '../api/posts'
import { usePostPages } from './usePostPages'

function postOrder(post: Post) {
  // The API emits UTC timestamps with optional fractional seconds.
  const value = post.created_at.replace(/(?:Z|\+00:00)$/, '')
  return (value.includes('.') ? value : value + '.').padEnd(26, '0') + post.id
}

function useNewPosts(token: string, active: boolean, newest: string | null) {
  const [available, setAvailable] = useState(false)
  const check = useRef<AbortController | null>(null)
  const wasActive = useRef(active)

  useEffect(() => {
    const returned = active && !wasActive.current
    wasActive.current = active
    if (!active || newest === null || available) return

    function checkFirstPage() {
      if (document.visibilityState !== 'visible' || check.current) return
      const controller = new AbortController()
      check.current = controller
      void getPosts(token, null, controller.signal, { cursor: null })
        .then(({ items }) => {
          if (
            !controller.signal.aborted &&
            newest !== null &&
            items.some((post) => postOrder(post) > newest)
          ) {
            setAvailable(true)
          }
        })
        .catch(() => {
          // A failed background check must not replace the visible feed.
        })
        .finally(() => {
          if (check.current === controller) check.current = null
        })
    }

    if (returned) checkFirstPage()
    window.addEventListener('focus', checkFirstPage)
    document.addEventListener('visibilitychange', checkFirstPage)
    window.addEventListener('online', checkFirstPage)
    return () => {
      window.removeEventListener('focus', checkFirstPage)
      document.removeEventListener('visibilitychange', checkFirstPage)
      window.removeEventListener('online', checkFirstPage)
      check.current?.abort()
      check.current = null
    }
  }, [token, active, newest, available])

  function clear() {
    check.current?.abort()
    check.current = null
    setAvailable(false)
  }

  return { available, clear }
}

type FeedAction = { kind: 'delete'; postId: string } | { kind: 'pin' | 'seen' }

export function useFeed(token: string, active: boolean) {
  const pages = usePostPages(token, { mainFeed: true })
  const { posts, hasLoaded } = pages
  const { newest, unseenId } = useMemo(() => {
    let newest = ''
    let newestUnseen = ''
    let unseenId: string | null = null
    for (const post of posts) {
      const key = postOrder(post)
      if (key > newest) newest = key
      if (post.is_new && key > newestUnseen) {
        newestUnseen = key
        unseenId = post.id
      }
    }
    return { newest: hasLoaded ? newest : null, unseenId }
  }, [posts, hasLoaded])
  const newPosts = useNewPosts(token, active, newest)
  const operation = useRef<AbortController | null>(null)
  const [action, setAction] = useState<FeedAction | null>(null)

  useEffect(
    () => () => {
      operation.current?.abort()
    },
    [],
  )

  function showNewPosts() {
    newPosts.clear()
    pages.reload()
    window.scrollTo(0, 0)
  }

  async function run(
    nextAction: FeedAction,
    execute: (signal: AbortSignal) => Promise<void>,
    onError: (reason: unknown) => void,
  ) {
    if (operation.current) return
    const controller = new AbortController()
    operation.current = controller
    setAction(nextAction)
    try {
      await execute(controller.signal)
    } catch (reason) {
      if (!controller.signal.aborted) onError(reason)
    } finally {
      operation.current = null
      if (!controller.signal.aborted) setAction(null)
    }
  }

  function refreshIfMissing(error: unknown) {
    if (error instanceof HttpError && error.status === 404) void pages.refresh()
  }

  function markSeen() {
    if (unseenId === null) return
    return run(
      { kind: 'seen' },
      async (signal) => {
        await markPostsSeen(token, unseenId, signal)
        if (!signal.aborted) await pages.refresh()
      },
      (error) => {
        refreshIfMissing(error)
        toast.error('Не удалось отметить записи просмотренными.')
      },
    )
  }

  function remove(postId: string) {
    return run(
      { kind: 'delete', postId },
      async (signal) => {
        await deletePost(token, postId, signal)
        if (signal.aborted) return
        pages.replacePost(postId, null)
        toast.success('Запись удалена.')
      },
      (error) => {
        toast.error(
          error instanceof HttpError && error.status === 403
            ? 'Удалить запись может только её автор.'
            : 'Не удалось удалить запись. Попробуй ещё раз.',
        )
      },
    )
  }

  function togglePin(postId: string, pinned: boolean) {
    return run(
      { kind: 'pin' },
      async (signal) => {
        await setPostPin(token, postId, !pinned, signal)
        if (signal.aborted) return
        newPosts.clear()
        pages.reload()
        if (!pinned) window.scrollTo(0, 0)
        toast.success(pinned ? 'Запись откреплена.' : 'Запись закреплена для обоих.')
      },
      (error) => {
        refreshIfMissing(error)
        toast.error('Не удалось изменить закрепление.')
      },
    )
  }

  return {
    ...pages,
    remove,
    deletingId: action?.kind === 'delete' ? action.postId : null,
    togglePin,
    pinning: action?.kind === 'pin',
    newPosts: newPosts.available,
    showNewPosts,
    hasUnseen: unseenId !== null,
    markingSeen: action?.kind === 'seen',
    markSeen,
  }
}
