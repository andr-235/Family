import { Check, Send, X } from 'lucide-react'
import { Button } from '../../components/Button'
import type { useChatComposer } from '../../hooks/useChatComposer'
import { ChatAttachmentPickers } from './ChatAttachmentPickers'
import { ChatPhotoFields } from './ChatPhotoFields'
import { ChatVideoFields } from './ChatVideoFields'

type Props = { token: string; composer: ReturnType<typeof useChatComposer> }

export function ChatComposer({ token, composer }: Props) {
  const { text, setText, submit, pending, failed, retry, cancelRetry, editing, reply } = composer
  const SubmitIcon = editing ? Check : Send

  return (
    <form className="chat-composer" onSubmit={submit}>
      {reply && (
        <div className="chat-composer-context">
          <span>{composer.replyMissing ? 'Сообщение удалено' : (reply.text ?? 'Вложение')}</span>
          <Button
            variant="plain"
            aria-label="Отменить ответ"
            disabled={pending || failed}
            onClick={composer.cancelReply}
          >
            <X size={18} aria-hidden="true" />
          </Button>
        </div>
      )}
      {editing && (
        <div className="chat-composer-context">
          <span>Редактирование сообщения</span>
          <Button variant="plain" disabled={pending} onClick={composer.cancelEdit}>
            Отмена
          </Button>
        </div>
      )}
      {composer.editFailed && (
        <span className="chat-send-error" role="alert">
          Не удалось сохранить правку. Попробуй ещё раз.
        </span>
      )}
      {failed && (
        <div className="chat-send-error">
          <span role="alert">Не удалось подтвердить отправку. Сообщение могло дойти.</span>
          <Button variant="plain" onClick={retry}>
            Повторить отправку
          </Button>
          <Button variant="plain" onClick={cancelRetry}>
            Вернуться к тексту
          </Button>
        </div>
      )}
      <ChatPhotoFields token={token} media={composer.media} disabled={composer.mediaDisabled} />
      <ChatVideoFields media={composer.media} disabled={composer.mediaDisabled} />
      <ChatAttachmentPickers media={composer.media} disabled={composer.mediaDisabled} />
      <textarea
        aria-label="Сообщение"
        placeholder="Сообщение"
        rows={1}
        maxLength={4000}
        value={text}
        readOnly={pending || failed}
        onChange={(event) => setText(event.currentTarget.value)}
      />
      <Button
        type="submit"
        className="chat-send"
        aria-label={editing ? 'Сохранить' : 'Отправить'}
        disabled={!composer.canSubmit}
      >
        <SubmitIcon size={20} aria-hidden="true" />
      </Button>
    </form>
  )
}
