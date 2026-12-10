import { ChevronLeft, ChevronRight, ImagePlus, X } from 'lucide-react'
import { useReducedMotion } from 'motion/react'
import * as m from 'motion/react-m'
import { Button } from '../../../components/Button'
import type { useNewPost } from '../../../hooks/useNewPost'
import { isHeif, photoAccept, photoLimit } from '../../../utils/photoFiles'
import { StoredPhotoPreview } from '../../../components/StoredPhotoPreview'

type Props = {
  token: string
  editing: boolean
  composer: Pick<
    ReturnType<typeof useNewPost>,
    'photos' | 'busy' | 'addPhotos' | 'removePhoto' | 'movePhoto'
  >
}

const photoDirections = [
  { step: -1, label: 'левее', Icon: ChevronLeft },
  { step: 1, label: 'правее', Icon: ChevronRight },
] as const

export function PostPhotoFields({ token, editing, composer }: Props) {
  const { photos, busy, addPhotos, removePhoto, movePhoto } = composer
  const reduceMotion = useReducedMotion()
  const pickerDisabled = busy || photos.length >= photoLimit

  return (
    <>
      {photos.length > 0 && (
        <ul className="new-post-photos" aria-label="Выбранные фото">
          {photos.map((photo, index) => {
            const alt = `Фото ${index + 1}`
            return (
              <m.li
                key={'url' in photo ? photo.url : photo.id}
                layout={editing && !reduceMotion ? 'position' : false}
                transition={{ duration: 0.34, ease: [0.35, 0, 0.3, 1] }}
              >
                {'url' in photo ? (
                  isHeif(photo.file) ? (
                    <span className="new-post-heif">{alt} · HEIF</span>
                  ) : (
                    <img src={photo.url} alt={alt} />
                  )
                ) : (
                  editing && <StoredPhotoPreview token={token} photoId={photo.id} alt={alt} />
                )}
                <Button
                  variant="plain"
                  disabled={busy}
                  aria-label={`Убрать фото ${index + 1}`}
                  onClick={() => removePhoto(index)}
                >
                  <X aria-hidden="true" size={17} />
                </Button>
                {editing && photos.length > 1 && (
                  <div className="post-photo-order">
                    {photoDirections.map(({ step, label, Icon }) => (
                      <Button
                        key={step}
                        variant="plain"
                        aria-label={`Фото ${index + 1}: ${label}`}
                        disabled={busy || index + step < 0 || index + step >= photos.length}
                        onClick={() => movePhoto(index, step)}
                      >
                        <Icon aria-hidden="true" size={17} />
                      </Button>
                    ))}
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
      <label className="new-post-picker" data-disabled={pickerDisabled}>
        <input
          className="sr-only"
          type="file"
          accept={photoAccept}
          multiple
          disabled={pickerDisabled}
          onChange={addPhotos}
        />
        <ImagePlus aria-hidden="true" size={21} />
        Добавить фото
      </label>
    </>
  )
}
