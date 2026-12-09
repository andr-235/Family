import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import type { RefObject } from 'react'
import type { Photo } from '../../../api/posts'
import { usePhotoSwipe } from '../../../hooks/usePhotoSwipe'
import { Button } from '../../../components/Button'
import { ViewerImage } from './ViewerImage'
import './PhotoViewer.css'

type Props = {
  dialog: RefObject<HTMLDialogElement | null>
  token: string
  photos: Photo[]
  index: number | null
  onMove: (step: number) => void
  onClose: () => void
}

export function PhotoViewer({ dialog, token, photos, index, onMove, onClose }: Props) {
  const count = photos.length
  const active = index === null ? undefined : photos[index]
  const swipe = usePhotoSwipe(count > 1, onMove)

  return (
    <dialog
      className="photo-viewer"
      ref={dialog}
      aria-label="Полноэкранный просмотр фото"
      onClose={onClose}
      onKeyDown={(event) => {
        if (count < 2 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
        const step = event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0
        if (!step || index === null || !photos[index + step]) return
        event.preventDefault()
        if (event.target instanceof HTMLAnchorElement) {
          event.currentTarget.querySelector<HTMLButtonElement>('.photo-viewer-close')?.focus()
        }
        onMove(step)
      }}
    >
      <form method="dialog">
        <Button
          variant="plain"
          type="submit"
          className="photo-viewer-close"
          aria-label="Закрыть фото"
        >
          <X size={24} aria-hidden="true" />
        </Button>
      </form>
      {active && index !== null && (
        <>
          <div className="photo-viewer-stage" data-swipe={count > 1 || undefined} {...swipe}>
            <ViewerImage
              key={active.id}
              token={token}
              photoId={active.id}
              heif={['image/heif', 'image/heic'].includes(active.content_type)}
              alt={`Фото ${index + 1} из ${count}`}
            />
          </div>
          {count > 1 && (
            <>
              <Button
                variant="plain"
                className="photo-viewer-prev"
                aria-label="Предыдущее фото"
                aria-disabled={index === 0}
                onClick={() => onMove(-1)}
              >
                <ChevronLeft size={24} aria-hidden="true" />
              </Button>
              <Button
                variant="plain"
                className="photo-viewer-next"
                aria-label="Следующее фото"
                aria-disabled={index === count - 1}
                onClick={() => onMove(1)}
              >
                <ChevronRight size={24} aria-hidden="true" />
              </Button>
              <span className="photo-viewer-count" aria-live="polite">
                {index + 1} из {count}
              </span>
            </>
          )}
        </>
      )}
    </dialog>
  )
}
