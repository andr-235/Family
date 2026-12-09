import { ChevronLeft, ChevronRight, ImagePlus, Video, X } from 'lucide-react'
import { useReducedMotion } from 'motion/react'
import * as m from 'motion/react-m'
import type { Post } from '../../../api/posts'
import { Button } from '../../../components/Button'
import { PageHeader } from '../../../components/PageHeader'
import { StoredPhotoPreview } from './StoredPhotoPreview'
import { isHeif, photoLimit, useNewPost } from '../../../hooks/useNewPost'
import './NewPost.css'

type Props = {
  token: string
  accountId: string
  onBack: () => void
  onPublished: (post?: Post) => void
  post?: Post
}

export function NewPost({ token, accountId, onBack, onPublished, post }: Props) {
  const reduceMotion = useReducedMotion()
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
    chooseVideo,
    removeVideo,
    upload,
    submitError,
    addPhotos,
    removePhoto,
    movePhoto,
    changeText,
    publish,
  } = useNewPost(token, accountId, onPublished, post)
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
        {photos.length > 0 && (
          <ul className="new-post-photos" aria-label="Выбранные фото">
            {photos.map((photo, index) => {
              const alt = `Фото ${index + 1}`
              return (
                <m.li
                  key={'url' in photo ? photo.url : photo.id}
                  layout={post && !reduceMotion ? 'position' : false}
                  transition={{ duration: 0.34, ease: [0.35, 0, 0.3, 1] }}
                >
                  {'url' in photo ? (
                    isHeif(photo.file) ? (
                      <span className="new-post-heif">{alt} · HEIF</span>
                    ) : (
                      <img src={photo.url} alt={alt} />
                    )
                  ) : (
                    post && <StoredPhotoPreview token={token} photoId={photo.id} alt={alt} />
                  )}
                  <Button
                    variant="plain"
                    disabled={busy}
                    aria-label={`Убрать фото ${index + 1}`}
                    onClick={() => removePhoto(index)}
                  >
                    <X aria-hidden="true" size={17} />
                  </Button>
                  {post && photos.length > 1 && (
                    <div className="post-photo-order">
                      <Button
                        variant="plain"
                        disabled={busy || index === 0}
                        aria-label={`Фото ${index + 1}: левее`}
                        onClick={() => movePhoto(index, -1)}
                      >
                        <ChevronLeft aria-hidden="true" size={17} />
                      </Button>
                      <Button
                        variant="plain"
                        disabled={busy || index === photos.length - 1}
                        aria-label={`Фото ${index + 1}: правее`}
                        onClick={() => movePhoto(index, 1)}
                      >
                        <ChevronRight aria-hidden="true" size={17} />
                      </Button>
                    </div>
                  )}
                </m.li>
              )
            })}
          </ul>
        )}
        <p className="new-post-count">
          {photos.length} из {photoLimit} фото
        </p>
        <label className="new-post-picker" data-disabled={busy || photos.length >= photoLimit}>
          <input
            className="sr-only"
            type="file"
            accept="image/jpeg,image/png,image/webp,image/heif,image/heic,.heif,.heic"
            multiple
            disabled={busy || photos.length >= photoLimit}
            onChange={addPhotos}
          />
          <ImagePlus aria-hidden="true" size={21} />
          Добавить фото
        </label>
        <div className="new-post-video">
          <label className="new-post-picker" data-disabled={busy}>
            <input
              className="sr-only"
              type="file"
              accept="video/mp4,video/webm,.mp4,.webm"
              disabled={busy}
              onChange={chooseVideo}
            />
            <Video aria-hidden="true" size={21} />
            {video ? 'Заменить видео' : 'Добавить видео'}
          </label>
          {video && (
            <div className="new-post-draft">
              <span>{video instanceof File ? video.name : 'Прикреплено видео'}</span>
              <Button
                variant="plain"
                className="new-post-discard"
                disabled={busy}
                onClick={removeVideo}
              >
                Убрать видео
              </Button>
            </div>
          )}
          <p className="new-post-count">Одно видео MP4 или WebM, до 30 секунд и 20 МБ</p>
        </div>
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
