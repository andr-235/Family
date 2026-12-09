import { MessageCircle, Pencil, Reply, Send, Trash2, X } from 'lucide-react'
import { useId, useRef } from 'react'
import { Button } from '../../../components/Button'
import { CommentReference } from './CommentReference'
import { usePostComments } from '../../../hooks/usePostComments'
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
  const {
    open,
    items,
    error,
    draft,
    setDraft,
    busy,
    editing,
    setEditing,
    replyToId,
    setReplyToId,
    saveEdit,
    toggle,
    retry,
    publish,
    remove,
    unread,
    hasMore,
    loadingMore,
    loadMore,
    pageError,
  } = usePostComments(token, postId, unreadId, initiallyOpen)
  const byId = new Map(items?.map((item) => [item.id, item]))
  const replyTo = replyToId ? byId.get(replyToId) : undefined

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
                  <li key={item.id}>
                    <div className="post-comment-content">
                      <span>{item.author_id === accountId ? 'Ты' : 'Участник семьи'}</span>
                      {item.reply_to_id && (
                        <CommentReference
                          parent={byId.get(item.reply_to_id)}
                          accountId={accountId}
                        />
                      )}
                      {editing?.id === item.id ? (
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
                            value={editing.text}
                            onChange={(event) =>
                              setEditing({ id: item.id, text: event.target.value })
                            }
                          />
                          <div>
                            <Button
                              variant="plain"
                              disabled={busy}
                              onClick={() => setEditing(null)}
                            >
                              Отмена
                            </Button>
                            <Button
                              variant="plain"
                              type="submit"
                              disabled={
                                busy || !editing.text.trim() || editing.text.trim() === item.text
                              }
                            >
                              Сохранить
                            </Button>
                          </div>
                        </form>
                      ) : (
                        <p>{item.text}</p>
                      )}
                    </div>
                    {editing?.id !== item.id && (
                      <div className="post-comment-actions">
                        <Button
                          variant="plain"
                          className="post-comment-action"
                          aria-label="Ответить на комментарий"
                          disabled={busy || editing !== null}
                          onClick={() => {
                            setReplyToId(item.id)
                            composer.current?.focus()
                          }}
                        >
                          <Reply size={16} aria-hidden="true" />
                        </Button>
                        {item.author_id === accountId && (
                          <>
                            <Button
                              variant="plain"
                              className="post-comment-action"
                              aria-label="Изменить свой комментарий"
                              disabled={busy || editing !== null}
                              onClick={() => setEditing({ id: item.id, text: item.text })}
                            >
                              <Pencil size={16} aria-hidden="true" />
                            </Button>
                            <Button
                              variant="plain"
                              className="post-comment-action"
                              aria-label="Удалить свой комментарий"
                              disabled={busy || editing !== null}
                              onClick={() => void remove(item.id)}
                            >
                              <Trash2 size={16} aria-hidden="true" />
                            </Button>
                          </>
                        )}
                      </div>
                    )}
                  </li>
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
            <form
              className="post-comments-form"
              onSubmit={(event) => {
                event.preventDefault()
                void publish()
              }}
            >
              {replyToId && (
                <div className="post-comment-reply">
                  <CommentReference parent={replyTo} accountId={accountId} />
                  <Button
                    variant="plain"
                    className="post-comment-action"
                    aria-label="Отменить ответ"
                    disabled={busy}
                    onClick={() => {
                      setReplyToId(null)
                      composer.current?.focus()
                    }}
                  >
                    <X size={16} aria-hidden="true" />
                  </Button>
                </div>
              )}
              <textarea
                ref={composer}
                aria-label="Текст комментария"
                placeholder="Написать комментарий…"
                rows={2}
                value={draft}
                maxLength={1000}
                onChange={(event) => setDraft(event.target.value)}
                readOnly={busy}
              />
              <Button
                type="submit"
                className="post-comment-send"
                aria-label="Отправить комментарий"
                disabled={busy || !draft.trim() || Boolean(replyToId && !replyTo)}
              >
                <Send size={17} aria-hidden="true" />
              </Button>
            </form>
          </>
        )}
      </section>
    </div>
  )
}
