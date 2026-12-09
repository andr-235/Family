import { Pencil, Reply, Trash2 } from 'lucide-react'
import type { PostComment } from '../../../api/comments'
import { Button } from '../../../components/Button'
import type { usePostComments } from '../../../hooks/usePostComments'
import { CommentReference } from './CommentReference'

type Props = {
  item: PostComment
  parent?: PostComment
  accountId: string
  onReply: () => void
  comments: Pick<
    ReturnType<typeof usePostComments>,
    'busy' | 'editing' | 'setEditing' | 'saveEdit' | 'remove'
  >
}

export function CommentItem({ item, parent, accountId, onReply, comments }: Props) {
  const { busy, editing, setEditing, saveEdit, remove } = comments
  const own = item.author_id === accountId
  const edit = editing?.id === item.id ? editing : null
  const actionsDisabled = busy || editing !== null
  const actions = [{ id: 'reply', label: 'Ответить на комментарий', Icon: Reply, onClick: onReply }]
  if (own) {
    actions.push(
      {
        id: 'edit',
        label: 'Изменить свой комментарий',
        Icon: Pencil,
        onClick: () => setEditing({ id: item.id, text: item.text }),
      },
      {
        id: 'delete',
        label: 'Удалить свой комментарий',
        Icon: Trash2,
        onClick: () => void remove(item.id),
      },
    )
  }

  return (
    <li>
      <div className="post-comment-content">
        <span>{own ? 'Ты' : 'Участник семьи'}</span>
        {item.reply_to_id && <CommentReference parent={parent} accountId={accountId} />}
        {edit ? (
          <form
            className="post-comment-edit"
            onSubmit={(event) => {
              event.preventDefault()
              void saveEdit()
            }}
          >
            <textarea
              aria-label="Редактировать текст комментария"
              rows={2}
              maxLength={1000}
              autoFocus
              readOnly={busy}
              value={edit.text}
              onChange={(event) => setEditing({ id: item.id, text: event.target.value })}
            />
            <div>
              <Button variant="plain" disabled={busy} onClick={() => setEditing(null)}>
                Отмена
              </Button>
              <Button
                variant="plain"
                type="submit"
                disabled={busy || !edit.text.trim() || edit.text.trim() === item.text}
              >
                Сохранить
              </Button>
            </div>
          </form>
        ) : (
          <p>{item.text}</p>
        )}
      </div>
      {!edit && (
        <div className="post-comment-actions">
          {actions.map(({ id, label, Icon, onClick }) => (
            <Button
              key={id}
              variant="plain"
              className="post-comment-action"
              aria-label={label}
              disabled={actionsDisabled}
              onClick={onClick}
            >
              <Icon size={16} aria-hidden="true" />
            </Button>
          ))}
        </div>
      )}
    </li>
  )
}
