import { Fragment } from 'react'
import { Avatar } from '../../components/Avatar'
import { Button } from '../../components/Button'
import type { ChatMessage as Message, ChatState } from '../../api/chat'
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
  const { history, load, paging } = useChatHistory(token, Boolean(state))
  const messages = history.data?.items ?? empty
  const onVisible = useChatRead(token, accountId, state, stateUpdatedAt, messages)
  const firstUnread = state?.first_unread_id ?? null
  const { ref, scroll } = useChatViewport({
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
            {paging.isError && paging.variables?.before != null
              ? 'Повторить загрузку'
              : 'Ранние сообщения'}
          </Button>
        )}
        {messages.map((message) => (
          <Fragment key={message.id}>
            {message.id === firstUnread && <p className="chat-divider">Новые сообщения</p>}
            <ChatMessage
              message={message}
              own={message.author_id === accountId}
              read={message.id === lastRead}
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
            {paging.isError && paging.variables?.after != null
              ? 'Повторить загрузку'
              : 'Поздние сообщения'}
          </Button>
        )}
      </div>
      <ChatComposer composer={composer} />
    </section>
  )
}
