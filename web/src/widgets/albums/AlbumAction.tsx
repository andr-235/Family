import '../../components/DeleteDialog.css'
import { useEffect, useRef, useState } from 'react'
import type { Album } from '../../api/albums'
import { Button } from '../../components/Button'

export function AlbumAction({
  action,
  album,
  saving,
  onClose,
  onSave,
}: {
  action: 'rename' | 'delete'
  album: Album
  saving: boolean
  onClose: () => void
  onSave: (name: string) => Promise<boolean>
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [name, setName] = useState(album.name)
  const deleting = action === 'delete'
  const title = deleting ? 'Удалить альбом?' : 'Переименовать альбом'
  const trimmed = name.trim()
  const blocked = saving || (!deleting && (!trimmed || trimmed === album.name))

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  async function submit() {
    if (!blocked && (await onSave(trimmed))) dialog.current?.close()
  }

  return (
    <dialog
      ref={dialog}
      className="delete-dialog album-dialog album-action"
      aria-label={title}
      onClose={onClose}
      onCancel={(event) => {
        if (saving) event.preventDefault()
      }}
    >
      <h2>{title}</h2>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        {deleting ? (
          <p>Альбом «{album.name}» исчезнет у обоих. Записи и фотографии останутся.</p>
        ) : (
          <label>
            Новое название
            <input
              maxLength={80}
              required
              value={name}
              readOnly={saving}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
        )}
        <Button
          variant="plain"
          className="delete-cancel"
          disabled={saving}
          onClick={() => dialog.current?.close()}
          autoFocus={deleting}
        >
          Отмена
        </Button>
        <Button
          variant="plain"
          type="submit"
          className={deleting ? 'delete-confirm' : 'album-dialog-save'}
          disabled={blocked}
        >
          {saving ? 'Сохраняем…' : deleting ? 'Удалить альбом' : 'Сохранить'}
        </Button>
      </form>
    </dialog>
  )
}
