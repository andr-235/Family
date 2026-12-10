import { Button } from '../../components/Button'
import { InlineVideoPlayer } from '../../components/InlineVideoPlayer'
import { chatPhotos, type ChatMessage as Message } from '../../api/chat'
import { useChatMessageMenu } from '../../hooks/useChatMessageMenu'
import { ChatMessageActions, type ChatAction } from './ChatMessageActions'
import { ChatPhotoGroup } from './ChatPhotoGroup'

const clock = new Intl.DateTimeFormat('ru', { hour: '2-digit', minute: '2-digit' })

type Props = {
  token: string
  message: Message
  own: boolean
  read: boolean
  disabled: boolean
  onAction: (action: ChatAction, message: Message) => void
  onQuote: (id: string) => void
}

export function ChatMessage({ token, message, own, read, disabled, onAction, onQuote }: Props) {
  const menu = useChatMessageMenu()
  const { reply } = message
  const photos = chatPhotos(message)
  const video = message.attachments.find(({ type }) => type === 'video')
  const hasMedia = Boolean(photos.length || video)
  return (
    <article
      className={own ? 'chat-message chat-message-own' : 'chat-message'}
      data-chat-message={message.id}
      tabIndex={-1}
    >
      <div className="chat-message-row">
        <div className="chat-bubble" data-media={hasMedia || undefined}>
          {reply?.deleted && <span className="chat-quote">Сообщение удалено</span>}
          {reply && !reply.deleted && (
            <Button variant="plain" className="chat-quote" onClick={() => onQuote(reply.id)}>
              {reply.text ?? 'Вложение'}
            </Button>
          )}
          {photos.length > 0 && (
            <div
              className="chat-message-media"
              {...menu.gesture}
              onContextMenu={(event) => {
                if (event.target instanceof Element && event.target.closest('dialog')) return
                event.preventDefault()
                menu.open()
              }}
            >
              <ChatPhotoGroup token={token} photos={photos} />
            </div>
          )}
          {video && (
            <InlineVideoPlayer
              key={video.id}
              token={token}
              video={video}
              label="Видео в сообщении"
              startOnClick
            />
          )}
          {(message.text || !hasMedia) && (
            <span
              className="chat-message-text"
              {...menu.gesture}
              onContextMenu={(event) => {
                event.preventDefault()
                menu.open()
              }}
            >
              {message.text ?? 'Вложение'}
            </span>
          )}
          <time dateTime={message.created_at}>{clock.format(new Date(message.created_at))}</time>
          {message.edited_at && <small className="chat-edited">Изменено</small>}
        </div>
        <ChatMessageActions
          menu={menu}
          own={own}
          disabled={disabled}
          onAction={(action) => onAction(action, message)}
        />
      </div>
      {read && <small className="chat-receipt">Прочитано</small>}
    </article>
  )
}
