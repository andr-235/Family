import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { deletePost, getPosts, restorePost, setPostPin } from '../api/posts'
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

  useEffect(() => {
    if (!active || newest === null || available) return

    function checkFirstPage() {
      if (document.visibilityState !== 'visible' || check.current) return
      const controller = new AbortController()
      check.current = controller
      void getPosts(token, null, controller.signal, { cursor: null }).then(({ items }) => {
        if (!controller.signal.aborted && newest !== null && items.some((post) => postOrder(post) > newest)) {
          setAvailable(true)
        }
      }).catch(() => {
        // A failed background check must not replace the visible feed.
      }).finally(() => {
        if (check.current === controller) check.current = null
      })
    }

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

export function useFeed(token: string, active: boolean) {
  const pages = usePostPages(token, { mainFeed: true })
  const newest = pages.hasLoaded
    ? pages.posts.reduce((head, post) => {
        const key = postOrder(post)
        return key > head ? key : head
      }, '')
    : null
  const newPosts = useNewPosts(token, active, newest)
  const operation = useRef<AbortController | null>(null)
  const undoToast = useRef<string | number | undefined>(undefined)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [pinning, setPinning] = useState(false)

  useEffect(() => () => {
    operation.current?.abort()
    if (undoToast.current !== undefined) toast.dismiss(undoToast.current)
  }, [])

  function showNewPosts() {
    newPosts.clear()
    pages.reload()
    window.scrollTo(0, 0)
  }

  async function undoDelete(postId: string) {
    if (operation.current) return
    const controller = new AbortController()
    operation.current = controller
    try {
      await restorePost(token, postId, controller.signal)
      if (controller.signal.aborted) return
      pages.refresh()
      toast.success('Запись восстановлена.')
    } catch (error) {
      if (controller.signal.aborted) return
      toast.error(error instanceof HttpError && error.status === 410
        ? 'Срок восстановления записи истёк.'
        : 'Не удалось отменить удаление. Проверь «Удалённые записи» в профиле.')
    } finally {
      operation.current = null
    }
  }

  async function remove(postId: string) {
    if (operation.current) return
    const controller = new AbortController()
    operation.current = controller
    setDeletingId(postId)
    try {
      await deletePost(token, postId, controller.signal)
      if (controller.signal.aborted) return
      pages.replacePost(postId, null)
      if (undoToast.current !== undefined) toast.dismiss(undoToast.current)
      undoToast.current = toast.success('Запись удалена.', {
        duration: 8000,
        action: {
          label: 'Отменить',
          onClick: (event) => {
            if (operation.current) event.preventDefault()
            else void undoDelete(postId)
          },
        },
      })
    } catch (error) {
      if (controller.signal.aborted) return
      toast.error(error instanceof HttpError && error.status === 403
        ? 'Удалить запись может только её автор.'
        : 'Не удалось удалить запись. Попробуй ещё раз.')
    } finally {
      operation.current = null
      if (!controller.signal.aborted) setDeletingId(null)
    }
  }

  async function togglePin(postId: string, pinned: boolean) {
    if (operation.current) return
    const controller = new AbortController()
    operation.current = controller
    setPinning(true)
    try {
      await setPostPin(token, postId, !pinned, controller.signal)
      if (controller.signal.aborted) return
      newPosts.clear()
      pages.reload()
      if (!pinned) window.scrollTo(0, 0)
      toast.success(pinned ? 'Запись откреплена.' : 'Запись закреплена для обоих.')
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof HttpError && error.status === 404) pages.refresh()
      toast.error('Не удалось изменить закрепление.')
    } finally {
      operation.current = null
      if (!controller.signal.aborted) setPinning(false)
    }
  }

  return { ...pages, remove, deletingId, togglePin, pinning, newPosts: newPosts.available, showNewPosts }
}
