import { Maximize2 } from 'lucide-react'
import { useEffect } from 'react'
import { usePhoto } from '../../../hooks/usePhoto'
import { Button } from '../../../components/Button'

type Props = {
  token: string
  photoId: string
  alt: string
  state: string
  onResult: (ready: boolean) => void
  onOpen?: () => void
}

export function PostPhoto({ token, photoId, alt, state, onResult, onOpen }: Props) {
  const { frame, photo } = usePhoto(token, photoId, 'preview')
  const result = photo ? 'url' in photo : null

  useEffect(() => {
    if (state === 'pending' && result !== null) onResult(result)
  }, [state, result, onResult])

  return (
    <div className="feed-photo" data-state={state} ref={frame} aria-hidden={state !== 'current'}>
      {photo && 'url' in photo ? (
        <>
          <img src={photo.url} alt={alt} />
          {onOpen && (
            <Button
              variant="plain"
              className="photo-viewer-trigger"
              aria-haspopup="dialog"
              aria-label={`Открыть на весь экран: ${alt}`}
              onClick={onOpen}
            >
              <Maximize2 size={17} aria-hidden="true" />
            </Button>
          )}
        </>
      ) : (
        <span role="status">{photo ? 'Фото недоступно' : 'Загружаем фото…'}</span>
      )}
    </div>
  )
}
