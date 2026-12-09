import { useEffect, useRef } from 'react'
import { Button } from '../../components/Button'
import { useAlbumCover } from '../../hooks/useAlbumCover'
import { AlbumCover } from './AlbumCover'

type Props = {
  albumId: string
  token: string
  onClose: () => void
  onSaved: () => void
}

export function AlbumCoverDialog({ albumId, token, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const { page, choices, chosenCover, setChosenCover, saving, goTo, retry, save } = useAlbumCover(
    albumId,
    token,
    () => {
      dialog.current?.close()
      onSaved()
    },
  )
  const title = 'Обложка альбома'
  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  return (
    <dialog
      ref={dialog}
      className="post-delete-dialog album-dialog album-contents"
      aria-label={title}
      onClose={onClose}
      onCancel={(event) => {
        if (saving) event.preventDefault()
      }}
    >
      <h2>{title}</h2>
      <fieldset disabled={saving}>
        <legend className="sr-only">{title}</legend>
        <label className="album-choice">
          <input
            type="radio"
            name="album-cover"
            checked={chosenCover === null}
            onChange={() => setChosenCover(null)}
          />
          Автоматически
        </label>
        {page === null && <p role="status">Загружаем…</p>}
        {page === 'error' && (
          <>
            <p role="alert">Не удалось загрузить список.</p>
            <Button variant="plain" onClick={retry}>
              Повторить
            </Button>
          </>
        )}
        {page && page !== 'error' && (
          <>
            {choices.length === 0 && <p>На этой странице пока нет фото.</p>}
            {choices.map(({ id, label }) => (
              <label key={id} className="album-choice">
                <input
                  type="radio"
                  name="album-cover"
                  checked={id === chosenCover}
                  onChange={() => setChosenCover(id)}
                />
                <AlbumCover token={token} photoId={id} />
                <span>{label}</span>
              </label>
            ))}
            <div className="albums-pages">
              {typeof page.previous_offset === 'number' && (
                <Button variant="plain" onClick={() => goTo(page.previous_offset)}>
                  Назад
                </Button>
              )}
              {typeof page.next_offset === 'number' && (
                <Button variant="plain" onClick={() => goTo(page.next_offset)}>
                  Дальше
                </Button>
              )}
            </div>
          </>
        )}
      </fieldset>
      <form method="dialog">
        <Button type="submit" variant="plain" className="post-delete-cancel" disabled={saving}>
          Отмена
        </Button>
        <Button
          variant="plain"
          className="album-dialog-save"
          onClick={() => void save()}
          disabled={saving || chosenCover === undefined}
        >
          {saving ? 'Сохраняем…' : 'Сохранить'}
        </Button>
      </form>
    </dialog>
  )
}
