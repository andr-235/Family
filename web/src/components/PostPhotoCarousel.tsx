import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { Photo } from '../api/posts'
import { usePhotoCarousel } from '../hooks/usePhotoCarousel'
import { usePhotoSwipe } from '../hooks/usePhotoSwipe'
import { PostPhoto } from './PostPhoto'
import './PostPhotoCarousel.css'

type Props = { postId: string; photos: Photo[]; token: string; initialPhotoId?: string }

export function PostPhotoCarousel({ postId, photos, token, initialPhotoId }: Props) {
  const { index, frames, pending, failed, move, settle } = usePhotoCarousel(photos, initialPhotoId)
  const count = photos.length
  const swipe = usePhotoSwipe(count > 1, move)
  const controls = [
    { direction: 'prev', label: 'Предыдущее фото', Icon: ChevronLeft, step: -1, disabled: index === 0 },
    { direction: 'next', label: 'Следующее фото', Icon: ChevronRight, step: 1, disabled: index === count - 1 },
  ]
  if (count === 0) return null

  return (
    <div className="feed-carousel">
      <div className="feed-photo-stack" data-swipe={count > 1 ? true : undefined} {...swipe}>
        {frames.map(({ photo, position, state }) => (
          <PostPhoto key={photo.id} token={token} postId={postId} photoId={photo.id}
            alt={`Фото ${position + 1} из ${count}`} state={state}
            onResult={(ready) => settle(position, ready)} />
        ))}
      </div>
      {count > 1 && (
        <>
          <span className="feed-photo-count" aria-live="polite">{index + 1} из {count}</span>
          <div className="feed-photo-dots" aria-hidden="true">
            {photos.map((photo, position) => <span key={photo.id} data-active={index === position} />)}
          </div>
          {controls.map(({ direction, label, Icon, step, disabled }) => (
            <button key={direction} type="button" className={`feed-photo-${direction}`}
              aria-label={label} onClick={() => move(step)} disabled={disabled}
              aria-disabled={pending || undefined}>
              <Icon aria-hidden="true" />
            </button>
          ))}
        </>
      )}
      {(pending || failed) && (
        <span className="feed-photo-message" role="status">
          {pending ? 'Загружаем фото…' : 'Не удалось загрузить фото'}
        </span>
      )}
    </div>
  )
}
