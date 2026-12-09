import { MessageCircle } from 'lucide-react'
import { useId, useRef } from 'react'
import { Button } from '../../../components/Button'
import { usePostComments } from '../../../hooks/usePostComments'
import { CommentItem } from './CommentItem'
import { CommentComposer } from './CommentComposer'
import './PostComments.css'

type Props = {
  postId: string
  token: string
  accountId: string
  unreadId: string | null
  initiallyOpen?: boolean
}

export function PostComments({ postId, token, accountId, unreadId, initiallyOpen }: Props) {
  const panelId = useId()
  const composer = useRef<HTMLTextAreaElement>(null)
  const comments = usePostComments(token, postId, unreadId, initiallyOpen)
  const {
    open,
    items,
    error,
    busy,
    toggle,
    retry,
    unread,
    hasMore,
    loadingMore,
    loadMore,
    pageError,
  } = comments
  const byId = new Map(items?.map((item) => [item.id, item]))
  const replyTo = comments.replyToId ? byId.get(comments.replyToId) : undefined

  function replyToComment(id: string) {
    comments.setReplyToId(id)
    composer.current?.focus()
  }

  return (
    <div className="post-comments">
      <Button
        variant="plain"
        className="post-comments-toggle"
        aria-controls={panelId}
        aria-expanded={open}
        onClick={toggle}
        disabled={busy}
      >
        <MessageCircle size={18} aria-hidden="true" />
        Комментарии
        {unread && (
          <span className="post-comments-unread" role="img" aria-label="Есть новые комментарии" />
        )}
      </Button>
      <section
        id={panelId}
        hidden={!open}
        className="post-comments-panel"
        aria-label="Комментарии к записи"
      >
        {open && error && (
          <div className="post-comments-note">
            <p role="alert">{error}</p>
            <Button variant="plain" onClick={retry}>
              Повторить
            </Button>
          </div>
        )}
        {open && !error && !items && (
          <p className="post-comments-note" role="status">
            Загружаем комментарии…
          </p>
        )}
        {open && items && (
          <>
            {items.length > 0 ? (
              <ul className="post-comments-list">
                {items.map((item) => (
                  <CommentItem
                    key={item.id}
                    item={item}
                    accountId={accountId}
                    comments={comments}
                    parent={item.reply_to_id ? byId.get(item.reply_to_id) : undefined}
                    onReply={() => replyToComment(item.id)}
                  />
                ))}
              </ul>
            ) : (
              <p className="post-comments-note">Пока нет комментариев.</p>
            )}
            {hasMore && (
              <div className="post-comments-note">
                {pageError && <p role="alert">{pageError}</p>}
                <Button variant="plain" disabled={busy} onClick={() => void loadMore()}>
                  {loadingMore ? 'Загружаем…' : 'Загрузить ещё комментарии'}
                </Button>
              </div>
            )}
            <CommentComposer
              inputRef={composer}
              accountId={accountId}
              replyTo={replyTo}
              comments={comments}
            />
          </>
        )}
      </section>
    </div>
  )
}
