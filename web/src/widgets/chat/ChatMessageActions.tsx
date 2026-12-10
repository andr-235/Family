import { Ellipsis, Pencil, Reply, Trash2 } from 'lucide-react'
import { Button } from '../../components/Button'
import type { useChatMessageMenu } from '../../hooks/useChatMessageMenu'

const actions = [
  { id: 'reply', label: 'Ответить', Icon: Reply },
  { id: 'edit', label: 'Изменить', Icon: Pencil },
  { id: 'delete', label: 'Удалить', Icon: Trash2 },
] as const

export type ChatAction = (typeof actions)[number]['id']

type Props = {
  menu: ReturnType<typeof useChatMessageMenu>
  own: boolean
  disabled: boolean
  onAction: (action: ChatAction) => void
}

export function ChatMessageActions({ menu, own, disabled, onAction }: Props) {
  return (
    <details
      ref={menu.panel}
      className="chat-message-actions"
      name="chat-message-actions"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && event.currentTarget.open) menu.close()
      }}
    >
      <summary ref={menu.trigger} role="button" aria-label="Действия с сообщением">
        <Ellipsis size={18} aria-hidden="true" />
      </summary>
      <div className="chat-actions-panel">
        {actions
          .filter(({ id }) => own || id === 'reply')
          .map(({ id, label, Icon }) => (
            <Button
              key={id}
              className={id === 'delete' ? 'chat-remove-action' : undefined}
              variant="plain"
              disabled={disabled}
              onClick={() => {
                menu.close()
                onAction(id)
              }}
            >
              <Icon size={16} aria-hidden="true" /> {label}
            </Button>
          ))}
      </div>
    </details>
  )
}
