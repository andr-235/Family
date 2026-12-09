import { usePostPhoto } from '../hooks/usePostPhoto'

type Props = { token: string; postId: string; photoId: string; alt: string }

export function StoredPhotoPreview({ token, postId, photoId, alt }: Props) {
  const { frame, photo } = usePostPhoto(token, postId, photoId, 'preview')

  return (
    <div className="stored-photo-preview" ref={frame}>
      {photo && 'url' in photo
        ? <img src={photo.url} alt={alt} />
        : <span role="status">{photo ? 'Фото недоступно' : 'Загружаем…'}</span>}
    </div>
  )
}
