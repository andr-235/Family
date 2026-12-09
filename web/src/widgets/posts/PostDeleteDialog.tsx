import { Trash2 } from 'lucide-react'
import type { RefObject } from 'react'
import { Button } from '../../components/Button'

type Props = {
  dialog: RefObject<HTMLDialogElement | null>
  onClose: () => void
  onDelete: () => void
}

export function PostDeleteDialog({ dialog, onClose, onDelete }: Props) {
  async function confirmDelete() {
    const panel = dialog.current
    if (!panel?.open) return
    panel.close()
    // Дождаться закрытия, пока быстрый ответ API не убрал карточку вместе с диалогом.
    await Promise.allSettled(panel.getAnimations().map((animation) => animation.finished))
    if (panel.isConnected) onDelete()
  }

  return (
    <dialog
      ref={dialog}
      className="post-delete-dialog"
      aria-label="Удалить запись?"
      onClose={onClose}
    >
      <span className="post-delete-icon" aria-hidden="true">
        <Trash2 size={22} />
      </span>
      <h2>Удалить запись?</h2>
      <p>Запись исчезнет из ленты у обоих. Восстановить её не получится.</p>
      <form method="dialog">
        <Button variant="plain" type="submit" className="post-delete-cancel">
          Отмена
        </Button>
        <Button
          variant="plain"
          className="post-delete-confirm"
          onClick={() => void confirmDelete()}
        >
          Удалить запись
        </Button>
      </form>
    </dialog>
  )
}
