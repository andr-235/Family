import { Bookmark, BookmarkCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { setPostFavorite } from '../../api/favorites'
import { Button } from '../../components/Button'
import './PostFavoriteAction.css'

type Props = {
  token: string
  postId: string
  saved: boolean
  disabled?: boolean
  compact?: boolean
  onSavedChange: (saved: boolean) => void
}

export function PostFavoriteAction({
  token,
  postId,
  saved,
  disabled,
  compact,
  onSavedChange,
}: Props) {
  const [busy, setBusy] = useState(false)
  const pending = useRef<AbortController | null>(null)
  const label = saved ? 'Убрать из избранного' : 'В избранное'
  const Icon = saved ? BookmarkCheck : Bookmark

  useEffect(() => () => pending.current?.abort(), [])

  async function toggle() {
    if (pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    try {
      await setPostFavorite(token, postId, !saved, controller.signal)
      if (!controller.signal.aborted) {
        onSavedChange(!saved)
      }
    } catch {
      if (!controller.signal.aborted) toast.error('Не удалось изменить избранное.')
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return (
    <Button
      variant="plain"
      className={compact ? 'favorite-action-compact' : undefined}
      aria-label={compact ? label : undefined}
      title={compact ? label : undefined}
      disabled={disabled || busy}
      onClick={() => void toggle()}
    >
      <Icon aria-hidden="true" size={compact ? 21 : 17} />
      {!compact && label}
    </Button>
  )
}
