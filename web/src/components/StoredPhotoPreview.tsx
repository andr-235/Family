import { usePhoto } from '../hooks/usePhoto'

type Props = { token: string; photoId: string; alt: string }

export function StoredPhotoPreview({ token, photoId, alt }: Props) {
  const { frame, photo } = usePhoto<HTMLSpanElement>(token, photoId, 'preview')

  return (
    <span className="stored-photo-preview" ref={frame}>
      {photo && 'url' in photo ? (
        <img src={photo.url} alt={alt} />
      ) : (
        <span role="status">{photo ? 'Фото недоступно' : 'Загружаем…'}</span>
      )}
    </span>
  )
}
