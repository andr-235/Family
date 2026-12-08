import { ChevronLeft, ImagePlus, X } from 'lucide-react'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { photoLimit, useNewPost } from '../hooks/useNewPost'
import './NewPost.css'

type Props = { token: string; onBack: () => void; onPublished: () => void }

export function NewPost({ token, onBack, onPublished }: Props) {
  const { photos, text, busy, canPublish, addPhotos, removePhoto, changeText, publish } =
    useNewPost(token, onPublished)

  return (
    <main>
      <PageHeader title="Новая запись" leading={
        <Button variant="plain" aria-label="Назад в ленту" disabled={busy} onClick={onBack}>
          <ChevronLeft aria-hidden="true" size={22} />
        </Button>
      } />
      <form className="new-post" onSubmit={(event) => void publish(event)} aria-busy={busy}>
        {photos.length > 0 && (
          <ul className="new-post-photos" aria-label="Выбранные фото">
            {photos.map(({ url }, index) => (
              <li key={url}>
                <img src={url} alt={`Фото ${index + 1}`} />
                <Button variant="plain" disabled={busy} aria-label={`Убрать фото ${index + 1}`}
                  onClick={() => removePhoto(url)}><X aria-hidden="true" size={17} /></Button>
              </li>
            ))}
          </ul>
        )}
        <p className="new-post-count">{photos.length} из {photoLimit} фото</p>
        <label className="new-post-picker" data-disabled={busy || photos.length >= photoLimit}>
          <input className="sr-only" type="file" accept="image/jpeg,image/png,image/webp" multiple
            disabled={busy || photos.length >= photoLimit} onChange={addPhotos} />
          <ImagePlus aria-hidden="true" size={21} />
          Добавить фото
        </label>
        <label className="new-post-caption">
          <span className="sr-only">Текст или подпись к фото</span>
          <textarea value={text} onChange={changeText} readOnly={busy} rows={4}
            placeholder="Подпись (необязательно)" />
        </label>
        <Button type="submit" disabled={busy || !canPublish}>
          {busy ? 'Публикуем…' : 'Опубликовать'}
        </Button>
      </form>
    </main>
  )
}
