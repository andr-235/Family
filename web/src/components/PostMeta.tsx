import type { ReactNode } from 'react'
import { UserRound } from 'lucide-react'
import './PostMeta.css'

type Props = { author: string; createdAt: string; actions?: ReactNode }
const date = new Intl.DateTimeFormat('ru', { dateStyle: 'medium' })

export function PostMeta({ author, createdAt, actions }: Props) {
  return (
    <header className="post-meta">
      <span className="post-author"><span className="post-avatar" aria-hidden="true"><UserRound size={20} /></span>{author}</span>
      <time dateTime={createdAt}>{date.format(new Date(createdAt))}</time>
      {actions}
    </header>
  )
}
