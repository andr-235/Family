import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { setPostLike, type LikeType } from '../api/likes'
import { updateCachedPostLike } from './usePostPages'

export function usePostLike(token: string, postId: string, like: LikeType | null) {
  const queryClient = useQueryClient()
  const [busy, setBusy] = useState(false)
  const pending = useRef<AbortController | null>(null)

  useEffect(() => () => pending.current?.abort(), [])

  async function changeLike(next: LikeType | null) {
    if (pending.current || next === like) return
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    try {
      await setPostLike(token, postId, next, controller.signal)
      if (!controller.signal.aborted) updateCachedPostLike(queryClient, postId, next)
    } catch {
      if (!controller.signal.aborted) toast.error('Не удалось изменить реакцию.')
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return { busy, changeLike }
}
