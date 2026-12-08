import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { getDeletedPosts, restorePost } from '../api/posts'
import type { DeletedPost } from '../api/posts'

export function useDeletedPosts(token: string) {
  const [items, setItems] = useState<DeletedPost[]>([])
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [restoringId, setRestoringId] = useState<string | null>(null)
  const restoration = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void getDeletedPosts(token, controller.signal).then((posts) => {
      if (!controller.signal.aborted) setItems(posts)
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true)
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [token, attempt])

  useEffect(() => () => restoration.current?.abort(), [])

  function retry() {
    setFailed(false)
    setLoading(true)
    setAttempt((value) => value + 1)
  }

  async function restore(postId: string) {
    if (restoration.current) return
    const controller = new AbortController()
    restoration.current = controller
    setRestoringId(postId)
    try {
      await restorePost(token, postId, controller.signal)
      if (controller.signal.aborted) return
      setItems((posts) => posts.filter(({ id }) => id !== postId))
      toast.success('Запись и все её фото вернулись в ленту.')
    } catch (error) {
      if (controller.signal.aborted) return
      const status = error instanceof HttpError ? error.status : undefined
      if (status === 404 || status === 409 || status === 410) {
        setItems((posts) => posts.filter(({ id }) => id !== postId))
      }
      if (status === 410) toast.error('Срок восстановления этой записи истёк.')
      else if (status === 404) toast.error('Эта запись больше недоступна.')
      else if (status === 409) toast.info('Эта запись уже в ленте.')
      else toast.error('Не удалось восстановить запись. Попробуй ещё раз.')
    } finally {
      restoration.current = null
      if (!controller.signal.aborted) setRestoringId(null)
    }
  }

  return { items, loading, failed, restoringId, retry, restore }
}
