import { Download, Ellipsis, FolderOpen, Link2, Pencil, Pin, PinOff, Trash2 } from 'lucide-react'
import { useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { toast } from 'sonner'
import { useZipDownload } from '../../hooks/useZipDownload'
import { Button } from '../../components/Button'
import './PostActions.css'

type Props = {
  postId?: string
  busy: boolean
  deleting: boolean
  pinned: boolean
  onPin: () => void
  onAlbum?: () => void
  favorite?: ReactNode
  zip?: { token: string; postId: string }
  onEdit?: () => void
  onDelete?: () => void
}

export function PostActions({
  postId,
  busy,
  deleting,
  pinned,
  onPin,
  onAlbum,
  zip,
  favorite,
  onEdit,
  onDelete,
}: Props) {
  const { downloadPost, downloading } = useZipDownload()
  const menu = useRef<HTMLDetailsElement>(null)
  const trigger = useRef<HTMLElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const [manualLink, setManualLink] = useState('')

  function closeMenu() {
    if (menu.current) menu.current.open = false
    trigger.current?.focus({ preventScroll: true })
  }

  async function copyPostLink() {
    if (!postId) return
    const url = new URL(`/posts/${encodeURIComponent(postId)}`, window.location.origin).href
    try {
      await navigator.clipboard.writeText(url)
      closeMenu()
      toast.success('Ссылка на запись скопирована.')
    } catch {
      setManualLink(url)
      toast.info('Буфер обмена недоступен. Скопируй ссылку из поля.')
    }
  }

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
      <details
        ref={menu}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget) && !dialog.current?.open) {
            event.currentTarget.open = false
          }
        }}
        onKeyDown={(event) => {
          if (event.key === 'Escape' && event.currentTarget.open && !dialog.current?.open) {
            event.currentTarget.open = false
            trigger.current?.focus()
          }
        }}
      >
        <summary ref={trigger} aria-label="Действия с записью">
          <Ellipsis size={22} aria-hidden="true" />
        </summary>
        <div className="post-actions-menu">
          <Button
            variant="plain"
            disabled={busy}
            onClick={() => {
              closeMenu()
              onPin()
            }}
          >
            {pinned ? (
              <PinOff size={17} aria-hidden="true" />
            ) : (
              <Pin size={17} aria-hidden="true" />
            )}
            {pinned ? 'Открепить' : 'Закрепить'}
          </Button>
          {favorite}
          {postId && (
            <Button variant="plain" disabled={busy} onClick={() => void copyPostLink()}>
              <Link2 size={17} aria-hidden="true" /> Скопировать ссылку
            </Button>
          )}
          {manualLink && (
            <input
              className="post-action-share-url"
              aria-label="Ссылка на запись"
              readOnly
              value={manualLink}
              onFocus={(event) => event.currentTarget.select()}
            />
          )}
          {onAlbum && (
            <Button
              variant="plain"
              disabled={busy}
              onClick={() => {
                closeMenu()
                onAlbum()
              }}
            >
              <FolderOpen size={17} aria-hidden="true" /> В альбом…
            </Button>
          )}
          {zip && (
            <Button
              variant="plain"
              disabled={busy}
              aria-disabled={downloading || undefined}
              onClick={() => void downloadPost(zip.token, zip.postId)}
            >
              <Download size={17} aria-hidden="true" />
              {downloading ? 'Готовим ZIP…' : 'Скачать все фото (ZIP)'}
            </Button>
          )}
          {onEdit && (
            <Button
              variant="plain"
              disabled={busy}
              onClick={() => {
                closeMenu()
                onEdit()
              }}
            >
              <Pencil size={17} aria-hidden="true" /> Редактировать
            </Button>
          )}
          {onDelete && (
            <Button
              variant="plain"
              className="post-action-delete"
              disabled={busy}
              onClick={askToDelete}
            >
              <Trash2 size={17} aria-hidden="true" /> Удалить
            </Button>
          )}
        </div>
      </details>
      <dialog
        ref={dialog}
        className="post-delete-dialog"
        aria-label="Удалить запись?"
        onClose={() => trigger.current?.focus()}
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
      {downloading && (
        <span className="sr-only" role="status">
          Готовим ZIP…
        </span>
      )}
      {deleting && (
        <span className="sr-only" role="status">
          Удаляем запись…
        </span>
      )}
    </div>
  )
}
