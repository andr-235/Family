import { Paperclip, RotateCcw, X } from 'lucide-react'
import { Button } from '../../components/Button'
import { StoredPhotoPreview } from '../../components/StoredPhotoPreview'
import type { useChatPhotos } from '../../hooks/useChatPhotos'
import { isHeif, photoAccept, photoLimit } from '../../utils/photoFiles'

type Props = {
  token: string
  media: ReturnType<typeof useChatPhotos>
  disabled: boolean
}

export function ChatPhotoFields({ token, media, disabled }: Props) {
  return (
    <>
      {media.photos.length > 0 && (
        <ul className="chat-photo-draft" aria-label="Выбранные фото">
          {media.photos.map((row, index) => {
            const alt = `Фото ${index + 1}`
            return (
              <li key={row.key} className="chat-draft-photo">
                {'stored' in row ? (
                  <StoredPhotoPreview token={token} photoId={row.stored.id} alt={alt} />
                ) : (
                  <>
                    {isHeif(row.file) ? (
                      <span className="chat-photo-placeholder">HEIF</span>
                    ) : (
                      <img src={row.url} alt={alt} />
                    )}
                    {!row.uploaded && !row.error && (
                      <progress
                        aria-label={`Загрузка ${row.file.name}`}
                        max={100}
                        value={row.progress}
                      />
                    )}
                    {row.error && (
                      <Button
                        variant="plain"
                        className="chat-photo-retry"
                        disabled={disabled}
                        aria-label={`Повторить загрузку ${row.file.name}`}
                        title={row.error}
                        onClick={() => media.retry(row.key)}
                      >
                        <RotateCcw size={17} aria-hidden="true" />
                        <span className="sr-only" role="status">
                          {row.error}
                        </span>
                      </Button>
                    )}
                  </>
                )}
                <Button
                  variant="plain"
                  className="chat-photo-remove"
                  disabled={disabled}
                  aria-label={`Убрать фото ${index + 1}`}
                  onClick={() => media.remove(row.key)}
                >
                  <X size={16} aria-hidden="true" />
                </Button>
              </li>
            )
          })}
        </ul>
      )}
      <label
        className="chat-photo-picker"
        data-disabled={disabled || media.photos.length >= photoLimit}
      >
        <input
          className="sr-only"
          type="file"
          accept={photoAccept}
          multiple
          disabled={disabled || media.photos.length >= photoLimit}
          onChange={(event) => {
            const files = Array.from(event.currentTarget.files ?? [])
            event.currentTarget.value = ''
            media.add(files)
          }}
        />
        <Paperclip size={21} aria-hidden="true" />
        <span className="sr-only">Добавить фото</span>
      </label>
    </>
  )
}
