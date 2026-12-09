import { Send, X } from 'lucide-react'
import type { RefObject } from 'react'
import type { PostComment } from '../../../api/comments'
import { Button } from '../../../components/Button'
import type { usePostComments } from '../../../hooks/usePostComments'
import { CommentReference } from './CommentReference'

type Props = {
  inputRef: RefObject<HTMLTextAreaElement | null>
  accountId: string
  replyTo?: PostComment
  comments: Pick<
    ReturnType<typeof usePostComments>,
    'draft' | 'setDraft' | 'busy' | 'replyToId' | 'setReplyToId' | 'publish'
  >
}

export function CommentComposer({ inputRef, accountId, replyTo, comments }: Props) {
  const { draft, setDraft, busy, replyToId, setReplyToId, publish } = comments

  function cancelReply() {
    setReplyToId(null)
    inputRef.current?.focus()
  }

  return (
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
            onClick={cancelReply}
          >
            <X size={16} aria-hidden="true" />
          </Button>
        </div>
      )}
      <textarea
        ref={inputRef}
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
  )
}
