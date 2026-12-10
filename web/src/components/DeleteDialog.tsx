import { Trash2 } from 'lucide-react'
import type { RefObject } from 'react'
import { Button } from './Button'
import './DeleteDialog.css'

type Props = {
  dialog: RefObject<HTMLDialogElement | null>
  title: string
  description: string
  confirmLabel: string
  onClose?: () => void
  onDelete: () => void
}

export function DeleteDialog({
  dialog,
  title,
  description,
  confirmLabel,
  onClose,
  onDelete,
}: Props) {
  function confirmDelete() {
    const panel = dialog.current
    if (!panel?.open) return
    panel.close()
    onDelete()
  }

  return (
    <dialog ref={dialog} className="delete-dialog" aria-label={title} onClose={onClose}>
      <span className="delete-icon" aria-hidden="true">
        <Trash2 size={22} />
      </span>
      <h2>{title}</h2>
      <p>{description}</p>
      <form method="dialog">
        <Button variant="plain" type="submit" className="delete-cancel">
          Отмена
        </Button>
        <Button variant="plain" className="delete-confirm" onClick={confirmDelete}>
          {confirmLabel}
        </Button>
      </form>
    </dialog>
  )
}
