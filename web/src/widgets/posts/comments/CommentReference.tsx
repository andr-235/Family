import { CornerDownRight } from 'lucide-react'
import type { PostComment } from '../../../api/comments'

export function CommentReference({
  parent,
  accountId,
}: {
  parent?: PostComment
  accountId: string
}) {
  const text = parent ? Array.from(parent.text.replace(/\s+/gu, ' ')) : []
  const snippet = text.slice(0, 72).join('') + (text.length > 72 ? '…' : '')
  return (
    <div className="post-comment-reference">
      <CornerDownRight size={14} aria-hidden="true" />
      <span>
        {parent
          ? `Ответ: ${parent.author_id === accountId ? 'твой комментарий' : 'участник семьи'} · ${snippet}`
          : 'Комментарий недоступен'}
      </span>
    </div>
  )
}
