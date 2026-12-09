import type { ReactNode } from 'react'
import { Avatar } from '../../components/Avatar'
import './PostMeta.css'

type Props = { author: string; avatar?: string; createdAt: string; actions?: ReactNode }
const date = new Intl.DateTimeFormat('ru', { dateStyle: 'medium' })

export function PostMeta({ author, avatar, createdAt, actions }: Props) {
  return (
    <header className="post-meta">
      <span className="post-author">
        <Avatar src={avatar} />
        {author}
      </span>
      <time dateTime={createdAt}>{date.format(new Date(createdAt))}</time>
      {actions}
    </header>
  )
}
