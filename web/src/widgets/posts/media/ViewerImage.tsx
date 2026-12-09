import { Download } from 'lucide-react'
import { getPhoto } from '../../../api/photos'
import { useFileDownload } from '../../../hooks/useFileDownload'
import { usePhoto } from '../../../hooks/usePhoto'
import { Button } from '../../../components/Button'

type ImageProps = { token: string; photoId: string; alt: string; heif: boolean }

export function ViewerImage({ token, photoId, alt, heif }: ImageProps) {
  const { frame, photo } = usePhoto(token, photoId, heif ? 'display' : 'original')
  const { download, downloading } = useFileDownload()

  function saveHeif() {
    return download(
      (signal) => getPhoto(token, photoId, signal),
      (file) => `family-${photoId}.${file.type.slice('image/'.length)}`,
      () => 'Не удалось скачать оригинал фото.',
    )
  }
  return (
    <div className="photo-viewer-image" ref={frame}>
      {photo && 'url' in photo ? (
        <>
          <img src={photo.url} alt={alt} draggable={false} />
          {heif ? (
            <Button
              variant="plain"
              className="photo-viewer-download"
              disabled={downloading}
              onClick={() => void saveHeif()}
              aria-label="Скачать оригинал фото"
            >
              <Download size={22} aria-hidden="true" />
            </Button>
          ) : (
            <a
              className="photo-viewer-download"
              href={photo.url}
              download={`family-${photoId}.${photo.extension}`}
              aria-label="Скачать оригинал фото"
            >
              <Download size={22} aria-hidden="true" />
            </a>
          )}
        </>
      ) : (
        <span role="status">{photo ? 'Фото недоступно' : 'Загружаем оригинал…'}</span>
      )}
    </div>
  )
}
