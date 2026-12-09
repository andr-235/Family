import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { deletePost } from '../api/posts'
import { usePostPages } from './usePostPages'

export function useFeed(token: string) {
  const { reload, ...pages } = usePostPages(token, { refreshOnReturn: true })

  const [deletingId, setDeletingId] = useState<string | null>(null)
  const deletion = useRef<AbortController | null>(null)

  useEffect(() => () => deletion.current?.abort(), [])

  async function remove(postId: string) {
    if (deletion.current) return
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

  return { ...pages, remove, deletingId }
}
