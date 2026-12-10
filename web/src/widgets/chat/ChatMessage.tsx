import type { ChatMessage as Message } from '../../api/chat'

const clock = new Intl.DateTimeFormat('ru', { hour: '2-digit', minute: '2-digit' })

export function ChatMessage({
  message,
  own,
  read,
}: {
  message: Message
  own: boolean
  read: boolean
}) {
  return (
    <article
      className={own ? 'chat-message chat-message-own' : 'chat-message'}
      data-chat-message={message.id}
    >
      <div className="chat-bubble">
        <span>{message.text ?? 'Вложение'}</span>
        <time dateTime={message.created_at}>{clock.format(new Date(message.created_at))}</time>
      </div>
      {read && <small className="chat-receipt">Прочитано</small>}
    </article>
  )
}
