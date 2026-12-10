import { Fragment } from 'react'
import { Avatar } from '../../components/Avatar'
import { Button } from '../../components/Button'
import { DeleteDialog } from '../../components/DeleteDialog'
import { useChatDelete } from '../../hooks/useChatDelete'
import type { ChatAction } from './ChatMessageActions'
import type { ChatMessage as Message, ChatState } from '../../api/chat'
import { HttpError } from '../../api/client'
import type { useChatComposer } from '../../hooks/useChatComposer'
import { useChatHistory } from '../../hooks/useChatHistory'
import { useChatRead } from '../../hooks/useChatRead'
import { useChatViewport } from '../../hooks/useChatViewport'
import { useHouseholdProfiles } from '../../hooks/useHouseholdProfiles'
import { ChatComposer } from './ChatComposer'
import { ChatMessage } from './ChatMessage'
import './ChatScreen.css'

const empty: Message[] = []

type Props = {
  token: string
  accountId: string
  state?: ChatState
  stateUpdatedAt: number
  composer: ReturnType<typeof useChatComposer>
  stateError: boolean
  retryState: () => void
}

export function ChatScreen({
  token,
  accountId,
  state,
  stateUpdatedAt,
  composer,
  stateError,
  retryState,
}: Props) {
  const household = useHouseholdProfiles()
  const partner = household?.profiles.find(({ id }) => id !== accountId)
  const { history, load, jump, paging } = useChatHistory(token, Boolean(state))
  const jumpId = paging.variables?.query.around
  const jumpMissing = paging.error instanceof HttpError && paging.error.status === 404
  const messages = history.data?.items ?? empty
  const onVisible = useChatRead(token, accountId, state, stateUpdatedAt, messages)
  const firstUnread = state?.first_unread_id ?? null
  const { ref, scroll, reveal, showMessage } = useChatViewport({
    messages,
    ready: Boolean(history.data),
    firstUnread,
    onVisible,
    onPage: load,
  })
  const partnerFrontier = state?.partner_read_position ?? 0
  const lastRead = messages.findLast(
    ({ author_id, position }) => author_id === accountId && position <= partnerFrontier,
  )?.id
  const error = stateError || history.isError
  const deletion = useChatDelete(token)

  function onAction(action: ChatAction, message: Message) {
    if (action === 'reply') composer.startReply(message)
    else if (message.author_id === accountId) {
      if (action === 'edit') composer.startEdit(message)
      else deletion.ask(message.id)
    }
  }

  function onQuote(id: string) {
    if (!reveal(id)) jump(id, showMessage)
  }

  return (
    <section className="chat-screen" aria-label="Семейный чат">
      <header className="chat-header">
        <Avatar src={household?.avatarFor(partner?.avatar_revision)} size={44} />
        <h1>{partner?.display_name || 'Чат'}</h1>
      </header>
      <div
        ref={ref}
        onScroll={scroll}
        role="log"
        aria-label="История сообщений"
        className="chat-log"
      >
        {jumpId && paging.isPending && (
          <p className="chat-status" role="status">
            Ищем сообщение…
          </p>
        )}
        {jumpId && paging.isError && (
          <div className="chat-status" role="status">
            {jumpMissing ? 'Сообщение удалено или недоступно.' : 'Не удалось открыть сообщение.'}
            {!jumpMissing && (
              <Button variant="plain" onClick={() => onQuote(jumpId)}>
                Повторить переход
              </Button>
            )}
          </div>
        )}
        {error && (
          <div className="chat-status" role="status">
            Не удалось обновить чат.
            <Button
              variant="plain"
              onClick={stateError ? retryState : () => void history.refetch()}
            >
              Повторить
            </Button>
          </div>
        )}
        {!history.data && !error && (
          <p className="chat-status" role="status">
            Загружаем сообщения…
          </p>
        )}
        {history.data && messages.length === 0 && <p className="chat-status">Сообщений пока нет</p>}
        {history.data?.older_cursor != null && (
          <Button
            variant="plain"
            className="chat-page-action"
            disabled={paging.isPending}
            onClick={() => load('older')}
          >
            {paging.isError && paging.variables?.query.before != null
              ? 'Повторить загрузку'
              : 'Ранние сообщения'}
          </Button>
        )}
        {messages.map((message) => (
          <Fragment key={message.id}>
            {message.id === firstUnread && <p className="chat-divider">Новые сообщения</p>}
            <ChatMessage
              token={token}
              message={message}
              own={message.author_id === accountId}
              read={message.id === lastRead}
              disabled={!composer.canChoose || deletion.busy}
              onAction={onAction}
              onQuote={onQuote}
            />
          </Fragment>
        ))}
        {history.data?.newer_cursor != null && (
          <Button
            variant="plain"
            className="chat-page-action"
            disabled={paging.isPending}
            onClick={() => load('newer')}
          >
            {paging.isError && paging.variables?.query.after != null
              ? 'Повторить загрузку'
              : 'Поздние сообщения'}
          </Button>
        )}
      </div>
      <ChatComposer token={token} composer={composer} />
      <DeleteDialog
        dialog={deletion.dialog}
        title="Удалить сообщение?"
        description="Сообщение исчезнет из чата у обоих. В ответах останется отметка об удалении."
        confirmLabel="Удалить"
        onDelete={deletion.confirm}
      />
    </section>
  )
}
