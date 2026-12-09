import { ChevronLeft, ChevronRight, Download, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { toast } from 'sonner'
import { getPostPhoto } from '../api/posts'
import type { Photo } from '../api/posts'
import { usePhotoSwipe } from '../hooks/usePhotoSwipe'
import { usePostPhoto } from '../hooks/usePostPhoto'
import { Button } from './Button'
import './PhotoViewer.css'

type Props = {
  dialog: RefObject<HTMLDialogElement | null>
  token: string
  postId: string
  photos: Photo[]
  index: number | null
  onMove: (step: number) => void
  onClose: () => void
}

export function PhotoViewer({ dialog, token, postId, photos, index, onMove, onClose }: Props) {
  const count = photos.length
  const active = index === null ? undefined : photos[index]
  const swipe = usePhotoSwipe(count > 1, onMove)

  return (
    <dialog className="photo-viewer" ref={dialog} aria-label="Полноэкранный просмотр фото"
      onClose={onClose} onKeyDown={(event) => {
        if (count < 2 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
        const step = event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0
        if (!step || index === null || !photos[index + step]) return
        event.preventDefault()
        if (event.target instanceof HTMLAnchorElement) {
          event.currentTarget.querySelector<HTMLButtonElement>('.photo-viewer-close')?.focus()
        }
        onMove(step)
      }}>
      <form method="dialog">
        <Button variant="plain" type="submit" className="photo-viewer-close" aria-label="Закрыть фото">
          <X size={24} aria-hidden="true" />
        </Button>
      </form>
      {active && index !== null && (
        <>
          <div className="photo-viewer-stage" data-swipe={count > 1 || undefined} {...swipe}>
            <ViewerImage key={active.id} token={token} postId={postId} photoId={active.id}
              heif={['image/heif', 'image/heic'].includes(active.content_type)}
              alt={`Фото ${index + 1} из ${count}`} />
          </div>
          {count > 1 && (
            <>
              <Button variant="plain" className="photo-viewer-prev" aria-label="Предыдущее фото"
                aria-disabled={index === 0} onClick={() => onMove(-1)}>
                <ChevronLeft size={24} aria-hidden="true" />
              </Button>
              <Button variant="plain" className="photo-viewer-next" aria-label="Следующее фото"
                aria-disabled={index === count - 1} onClick={() => onMove(1)}>
                <ChevronRight size={24} aria-hidden="true" />
              </Button>
              <span className="photo-viewer-count" aria-live="polite">{index + 1} из {count}</span>
            </>
          )}
        </>
      )}
    </dialog>
  )
}

type ImageProps = { token: string; postId: string; photoId: string; alt: string; heif: boolean }

function ViewerImage({ token, postId, photoId, alt, heif }: ImageProps) {
  const { frame, photo } = usePostPhoto(token, postId, photoId, heif ? 'display' : 'original')
  const download = useRef<AbortController | null>(null)
  const [downloading, setDownloading] = useState(false)
  useEffect(() => () => download.current?.abort(), [])

  async function saveHeif() {
    if (download.current) return
    const controller = new AbortController()
    download.current = controller
    setDownloading(true)
    try {
      const file = await getPostPhoto(token, postId, photoId, controller.signal)
      if (controller.signal.aborted) return
      const url = URL.createObjectURL(file)
      const link = document.createElement('a')
      link.href = url
      link.download = `family-${photoId}.${file.type.slice('image/'.length)}`
      document.body.append(link)
      try {
        link.click()
      } finally {
        link.remove()
        window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
      }
    } catch {
      if (!controller.signal.aborted) toast.error('Не удалось скачать оригинал фото.')
    } finally {
      download.current = null
      if (!controller.signal.aborted) setDownloading(false)
    }
  }
  return (
    <div className="photo-viewer-image" ref={frame}>
      {photo && 'url' in photo ? (
        <>
          <img src={photo.url} alt={alt} draggable={false} />
          {heif ? <Button variant="plain" className="photo-viewer-download" disabled={downloading}
            onClick={() => void saveHeif()} aria-label="Скачать оригинал фото">
            <Download size={22} aria-hidden="true" />
          </Button> : <a className="photo-viewer-download" href={photo.url}
            download={`family-${photoId}.${photo.extension}`} aria-label="Скачать оригинал фото">
            <Download size={22} aria-hidden="true" />
          </a>}
        </>
      ) : <span role="status">{photo ? 'Фото недоступно' : 'Загружаем оригинал…'}</span>}
    </div>
  )
}
