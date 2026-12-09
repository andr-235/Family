import { Heart } from 'lucide-react'
import { usePostHeart } from '../hooks/usePostHeart'
import { Button } from './Button'
import './PostHeart.css'

type Props = { postId: string; token: string; hearted: boolean; own: boolean }

export function PostHeart({ postId, token, hearted, own }: Props) {
  const { pressed, busy, toggle } = usePostHeart(token, postId, hearted)
  if (own) {
    return hearted ? (
      <span className="post-heart post-heart--active" role="img" aria-label="На запись поставили сердечко">
        <Heart size={20} aria-hidden="true" />
      </span>
    ) : null
  }

  return (
    <Button variant="plain" className={`post-heart${pressed ? ' post-heart--active' : ''}`}
      aria-label="Сердечко" aria-pressed={pressed} disabled={busy} onClick={() => void toggle()}>
      <Heart size={20} aria-hidden="true" />
    </Button>
  )
}
