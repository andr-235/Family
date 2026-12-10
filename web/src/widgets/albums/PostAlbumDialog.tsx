import '../../components/DeleteDialog.css'
import { useEffect, useRef } from 'react'
import type { Album } from '../../api/albums'
import { Button } from '../../components/Button'
import { usePostAlbum } from '../../hooks/usePostAlbum'
import './Albums.css'

type Props = {
  token: string
  postId: string
  onClose: () => void
  onSaved: (album: Album | undefined) => void
}

export function PostAlbumDialog({ token, postId, onClose, onSaved }: Props) {
  const { data, choice, setChoice, saving, failedSave, save, retry } = usePostAlbum(
    token,
    postId,
    (album) => {
      onSaved(album)
      dialog.current?.close()
    },
  )
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  return (
    <dialog
      ref={dialog}
      className="delete-dialog album-dialog"
      aria-label="Альбом записи"
      onClose={onClose}
      onCancel={(event) => {
        if (saving) event.preventDefault()
      }}
    >
      <h2>Альбом записи</h2>
      {data === null && <p role="status">Загружаем альбомы…</p>}
      {data === 'error' && (
        <>
          <p role="alert">Не удалось загрузить альбомы.</p>
          <Button variant="plain" className="delete-cancel" onClick={retry}>
            Повторить
          </Button>
        </>
      )}
      {data && data !== 'error' && (
        <>
          {data.albums.length === 0 && <p>Создай альбом в разделе «Профиль → Альбомы».</p>}
          {data.albums.length > 0 && (
            <label>
              Выбрать альбом
              <select
                value={choice}
                disabled={saving}
                onChange={(event) => setChoice(event.target.value)}
              >
                <option value="">Без альбома</option>
                {data.albums.map((album) => (
                  <option key={album.id} value={album.id}>
                    {album.name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </>
      )}
      {failedSave && <p role="alert">Не удалось сохранить альбом записи.</p>}
      <form method="dialog">
        <Button variant="plain" type="submit" className="delete-cancel" disabled={saving}>
          Отмена
        </Button>
        {data && data !== 'error' && data.albums.length > 0 && (
          <Button
            type="button"
            className="album-dialog-save"
            disabled={saving || choice === data.current}
            onClick={() => void save()}
          >
            {saving ? 'Сохраняем…' : 'Сохранить'}
          </Button>
        )}
      </form>
    </dialog>
  )
}
