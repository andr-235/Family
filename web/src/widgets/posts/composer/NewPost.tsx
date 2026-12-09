import type { Post } from '../../../api/posts'
import { Button } from '../../../components/Button'
import { PageHeader } from '../../../components/PageHeader'
import { useNewPost } from '../../../hooks/useNewPost'
import { PostPhotoFields } from './PostPhotoFields'
import { PostVideoField } from './PostVideoField'
import './NewPost.css'

type Props = {
  token: string
  accountId: string
  onBack: () => void
  onPublished: (post?: Post) => void
  post?: Post
}

export function NewPost({ token, accountId, onBack, onPublished, post }: Props) {
  const composer = useNewPost(token, accountId, onPublished, post)
  const {
    photos,
    text,
    eventDate,
    changeEventDate,
    busy,
    canPublish,
    draftStatus,
    loadingDraft,
    discardDraft,
    video,
    upload,
    submitError,
    changeText,
    publish,
  } = composer
  const uploadLabel =
    upload === 'processing' ? 'Файлы отправлены. Ждём ответа…' : 'Загружаем файлы…'
  const hasDraft = !post && (text.length > 0 || photos.length > 0 || video || eventDate !== '')

  return (
    <main>
      <PageHeader
        title={post ? 'Редактировать запись' : 'Новая запись'}
        back={{ label: 'Назад в ленту', onClick: onBack, disabled: busy && !loadingDraft }}
      />
      <p className="sr-only" role="status">
        {upload === null ? '' : uploadLabel}
      </p>
      <form className="new-post" onSubmit={(event) => void publish(event)} aria-busy={loadingDraft}>
        <PostPhotoFields token={token} editing={Boolean(post)} composer={composer} />
        <PostVideoField composer={composer} />
        <label className="new-post-caption">
          <span className="sr-only">Текст или подпись к фото</span>
          <textarea
            value={text}
            onChange={changeText}
            readOnly={busy}
            rows={4}
            placeholder="Подпись (необязательно)"
          />
        </label>
        <div className="new-post-event">
          <label htmlFor="post-event-date">
            Дата события <span>(необязательно)</span>
          </label>
          <div className="new-post-event-control">
            <input
              id="post-event-date"
              type="date"
              value={eventDate}
              disabled={busy}
              min="0001-01-01"
              max="9999-12-31"
              onChange={(event) => changeEventDate(event.currentTarget.value)}
            />
            {eventDate && (
              <Button
                className="new-post-discard"
                variant="plain"
                disabled={busy}
                onClick={() => changeEventDate('')}
              >
                Убрать дату
              </Button>
            )}
          </div>
        </div>
        {!post && draftStatus === 'unavailable' && (
          <p className="new-post-draft-status" role="status">
            Не удалось обновить черновик в браузере. После перезагрузки изменения могут пропасть.
          </p>
        )}
        {hasDraft && (
          <div className="new-post-draft">
            {draftStatus !== 'unavailable' && (
              <span>
                {draftStatus === 'saving'
                  ? 'Сохраняем черновик…'
                  : 'Черновик сохранён в этом браузере'}
              </span>
            )}
            <Button
              className="new-post-discard"
              variant="plain"
              disabled={busy}
              onClick={discardDraft}
            >
              Очистить черновик
            </Button>
          </div>
        )}
        {upload !== null && (
          <div className="new-post-upload">
            <div className="new-post-upload-label">
              <span>{uploadLabel}</span>
              {typeof upload === 'number' && <span aria-hidden="true">{upload}%</span>}
            </div>
            {upload !== 'processing' && (
              <progress
                max={100}
                value={typeof upload === 'number' ? upload : undefined}
                aria-label="Передача файлов"
              />
            )}
          </div>
        )}
        {submitError && (
          <p className="new-post-submit-error" role="alert">
            {submitError.message}
          </p>
        )}
        <Button type="submit" disabled={busy || !canPublish}>
          {busy
            ? post
              ? 'Сохраняем…'
              : 'Публикуем…'
            : submitError?.retryable
              ? 'Повторить отправку'
              : post
                ? 'Сохранить'
                : 'Опубликовать'}
        </Button>
      </form>
    </main>
  )
}
