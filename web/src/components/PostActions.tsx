import { Ellipsis, FolderOpen, Pencil, Pin, PinOff, Trash2 } from 'lucide-react'
import { useRef } from 'react'
import { Button } from './Button'
import './PostActions.css'

type Props = {
  busy: boolean
  deleting: boolean
  pinned: boolean
  onPin: () => void
  onAlbum?: () => void
  onEdit?: () => void
  onDelete?: () => void
}

export function PostActions({ busy, deleting, pinned, onPin, onAlbum, onEdit, onDelete }: Props) {
  const menu = useRef<HTMLDetailsElement>(null)
  const trigger = useRef<HTMLElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)

  function askToDelete() {
    dialog.current?.showModal()
    if (menu.current) menu.current.open = false
  }

  async function confirmDelete() {
    const panel = dialog.current
    if (!panel?.open) return
    panel.close()
    // Дождаться закрытия, пока быстрый ответ API не убрал карточку вместе с диалогом.
    await Promise.allSettled(panel.getAnimations().map((animation) => animation.finished))
    if (panel.isConnected) onDelete?.()
  }

  return (
    <div className="post-actions">
      <details ref={menu} onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget) && !dialog.current?.open) {
          event.currentTarget.open = false
        }
      }} onKeyDown={(event) => {
        if (event.key === 'Escape' && event.currentTarget.open && !dialog.current?.open) {
          event.currentTarget.open = false
          trigger.current?.focus()
        }
      }}>
        <summary ref={trigger} aria-label="Действия с записью">
          <Ellipsis size={22} aria-hidden="true" />
        </summary>
        <div className="post-actions-menu">
          <Button variant="plain" disabled={busy} onClick={() => {
            if (menu.current) menu.current.open = false
            trigger.current?.focus()
            onPin()
          }}>
            {pinned ? <PinOff size={17} aria-hidden="true" /> : <Pin size={17} aria-hidden="true" />}
            {pinned ? 'Открепить' : 'Закрепить'}
          </Button>
          {onAlbum && <Button variant="plain" disabled={busy} onClick={() => {
            if (menu.current) menu.current.open = false
            trigger.current?.focus()
            onAlbum()
          }}>
            <FolderOpen size={17} aria-hidden="true" /> В альбом…
          </Button>}
          {onEdit && <Button variant="plain" disabled={busy} onClick={onEdit}>
            <Pencil size={17} aria-hidden="true" /> Редактировать
          </Button>}
          {onDelete && <Button variant="plain" className="post-action-delete" disabled={busy} onClick={askToDelete}>
            <Trash2 size={17} aria-hidden="true" /> Удалить
          </Button>}
        </div>
      </details>
      <dialog ref={dialog} className="post-delete-dialog" aria-label="Удалить запись?"
        onClose={() => trigger.current?.focus()}>
        <span className="post-delete-icon" aria-hidden="true"><Trash2 size={22} /></span>
        <h2>Удалить запись?</h2>
        <p>Запись исчезнет из ленты. Её можно будет восстановить в профиле в течение 7 дней.</p>
        <form method="dialog">
          <Button variant="plain" type="submit" className="post-delete-cancel">Отмена</Button>
          <Button variant="plain" className="post-delete-confirm" onClick={() => void confirmDelete()}>Удалить запись</Button>
        </form>
      </dialog>
      {deleting && <span className="sr-only" role="status">Удаляем запись…</span>}
    </div>
  )
}
