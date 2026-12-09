import { UserRound } from 'lucide-react'
import './Avatar.css'

export function Avatar({ src, size = 20 }: { src?: string; size?: number }) {
  return (
    <span className="post-avatar" aria-hidden="true">
      {src ? <img src={src} alt="" draggable={false} /> : <UserRound size={size} />}
    </span>
  )
}
