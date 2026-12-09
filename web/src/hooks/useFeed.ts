import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { deletePost, setPostPin } from '../api/posts'
import { usePostPages } from './usePostPages'

export function useFeed(token: string) {
  const { reload, ...pages } = usePostPages(token, { refreshOnReturn: true, pinFirst: true })

  const [deletingId, setDeletingId] = useState<string | null>(null)
  const deletion = useRef<AbortController | null>(null)

  const pin = useRef<AbortController | null>(null)
  const [pinning, setPinning] = useState(false)
  useEffect(() => () => {
    deletion.current?.abort()
    pin.current?.abort()
  }, [])

  async function remove(postId: string) {
    if (deletion.current || pin.current) return
    const controller = new AbortController()
    deletion.current = controller
    setDeletingId(postId)
    try {
      await deletePost(token, postId, controller.signal)
      if (controller.signal.aborted) return
      reload()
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

  async function togglePin(postId: string, pinned: boolean) {
    if (pin.current || deletion.current) return
    const controller = new AbortController()
    pin.current = controller
    setPinning(true)
    try {
      await setPostPin(token, postId, !pinned, controller.signal)
      if (controller.signal.aborted) return
      reload()
      if (!pinned) window.scrollTo(0, 0)
      toast.success(pinned ? 'Запись откреплена.' : 'Запись закреплена для обоих.')
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof HttpError && error.status === 404) reload()
      toast.error('Не удалось изменить закрепление.')
    } finally {
      pin.current = null
      if (!controller.signal.aborted) setPinning(false)
    }
  }

  return { ...pages, remove, deletingId, togglePin, pinning }
}
