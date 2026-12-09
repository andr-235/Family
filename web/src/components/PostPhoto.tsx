import { useEffect } from 'react'
import { usePostPhoto } from '../hooks/usePostPhoto'
import { PhotoViewer } from './PhotoViewer'

type Props = {
  token: string
  postId: string
  photoId: string
  alt: string
  state: string
  onResult: (ready: boolean) => void
}

export function PostPhoto({ token, postId, photoId, alt, state, onResult }: Props) {
  const { frame, photo } = usePostPhoto(token, postId, photoId)
  const result = photo ? 'url' in photo : null

  useEffect(() => {
    if (state === 'pending' && result !== null) onResult(result)
  }, [state, result, onResult])

  return (
    <div className="feed-photo" data-state={state} ref={frame} aria-hidden={state !== 'current'}>
      {photo && 'url' in photo
        ? (
          <>
            <img src={photo.url} alt={alt} />
            {state === 'current' && <PhotoViewer src={photo.url} alt={alt}
              filename={`family-${photoId}.${photo.extension}`} />}
          </>
        )
        : <span role="status">{photo ? 'Фото недоступно' : 'Загружаем фото…'}</span>}
    </div>
  )
}
