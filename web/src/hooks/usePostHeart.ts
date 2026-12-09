import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { setPostHeart } from '../api/posts'

export function usePostHeart(token: string, postId: string, hearted: boolean) {
  const [change, setChange] = useState<{ from: boolean; to: boolean } | null>(null)
  const [busy, setBusy] = useState(false)
  const pending = useRef<AbortController | null>(null)
  const pressed = change && change.from === hearted ? change.to : hearted === true

  useEffect(() => () => pending.current?.abort(), [])

  async function toggle() {
    if (pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    try {
      await setPostHeart(token, postId, !pressed, controller.signal)
      if (!controller.signal.aborted) setChange({ from: hearted, to: !pressed })
    } catch {
      if (!controller.signal.aborted) toast.error('Не удалось изменить реакцию.')
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return { pressed, busy, toggle }
}
