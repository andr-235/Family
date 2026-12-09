import { useEffect, useRef } from 'react'
import { Button } from '../components/Button'
import type { AlbumChoice } from '../hooks/useAlbumContents'
import { useAlbumContents } from '../hooks/useAlbumContents'
import { usePostPhoto } from '../hooks/usePostPhoto'

type Props = {
  albumId: string
  token: string
  mode: 'add' | 'cover'
  onClose: () => void
  onSaved: () => void
}

function ChoicePhoto({ token, cover }: { token: string; cover: NonNullable<AlbumChoice['cover']> }) {
  const { frame, photo } = usePostPhoto<HTMLSpanElement>(token, cover.post_id, cover.photo_id, 'preview')
  return <span ref={frame} className="album-cover" aria-hidden="true">
    {photo && 'url' in photo && <img src={photo.url} alt="" draggable={false} />}
  </span>
}

export function AlbumContentsDialog({ albumId, token, mode, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const { setAttempt, page, setPage, chosenCover, setChosenCover, postIds, setPostIds, saving, show, save } =
    useAlbumContents(albumId, token, mode, () => { dialog.current?.close(); onSaved() })
  const title = mode === 'cover' ? 'Обложка альбома' : 'Добавить записи'
  useEffect(() => { dialog.current?.showModal() }, [])

  return (
    <dialog ref={dialog} className="post-delete-dialog album-dialog album-contents" aria-label={title}
      onClose={onClose} onCancel={(event) => { if (saving) event.preventDefault() }}>
      <h2>{title}</h2>
      {mode === 'add' && <p>Выбери свои записи без альбома. Уже распределённые записи не перемещаются.</p>}
      <fieldset disabled={saving}>
        <legend className="sr-only">{title}</legend>
        {mode === 'cover' && <label className="album-choice">
          <input type="radio" name="album-cover" checked={chosenCover === null} onChange={() => setChosenCover(null)} />
          Автоматически
        </label>}
        {page === null && <p role="status">Загружаем…</p>}
        {page === 'error' && <>
          <p role="alert">Не удалось загрузить список.</p>
          <Button variant="plain" onClick={() => { setPage(null); setAttempt((value) => value + 1) }}>Повторить</Button>
        </>}
        {page && page !== 'error' && <>
          {page.choices.length === 0 && <p>{mode === 'add' ? 'На этой странице нет записей.' : 'На этой странице пока нет фото.'}</p>}
          {page.choices.map(({ id, label, cover, note }) => <label key={id} className="album-choice">
            {mode === 'cover'
              ? <input type="radio" name="album-cover" checked={id === chosenCover} onChange={() => setChosenCover(id)} />
              : <input type="checkbox" checked={postIds.includes(id)} disabled={Boolean(note) || (postIds.length >= 50 && !postIds.includes(id))}
                onChange={(event) => setPostIds((items) => event.target.checked ? [...items, id] : items.filter((item) => item !== id))} />}
            {cover && <ChoicePhoto token={token} cover={cover} />}
            <span>{label}{note && <small>{note}</small>}</span>
          </label>)}
          <div className="albums-pages">
            {typeof page.previous_offset === 'number' && <Button variant="plain" onClick={() => show(page.previous_offset)}>Назад</Button>}
            {typeof page.next_offset === 'number' && <Button variant="plain" onClick={() => show(page.next_offset)}>Дальше</Button>}
          </div>
        </>}
      </fieldset>
      <form method="dialog">
        <Button type="submit" variant="plain" className="post-delete-cancel" disabled={saving}>Отмена</Button>
        <Button variant="plain" className="album-dialog-save" onClick={() => void save()}
          disabled={saving || (mode === 'cover' ? chosenCover === undefined : postIds.length === 0)}>
          {saving ? 'Сохраняем…' : mode === 'add' ? `Добавить (${postIds.length})` : 'Сохранить'}
        </Button>
      </form>
    </dialog>
  )
}
