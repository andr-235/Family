import { Send } from 'lucide-react'
import { Button } from '../../components/Button'
import type { useChatComposer } from '../../hooks/useChatComposer'

export function ChatComposer({ composer }: { composer: ReturnType<typeof useChatComposer> }) {
  const { text, setText, submit, pending, failed, retry, cancelRetry } = composer
  return (
    <form className="chat-composer" onSubmit={submit}>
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
        aria-label="Отправить"
        disabled={pending || failed || !text.trim()}
      >
        <Send size={20} aria-hidden="true" />
      </Button>
    </form>
  )
}
