import { FolderOpen } from 'lucide-react'
import { usePhoto } from '../../hooks/usePhoto'

export function AlbumCover({
  token,
  photoId,
  showPlaceholder = false,
}: {
  token: string
  photoId: string
  showPlaceholder?: boolean
}) {
  const { frame, photo } = usePhoto<HTMLSpanElement>(token, photoId, 'preview')

  return (
    <span ref={frame} className="album-cover" aria-hidden="true">
      {photo && 'url' in photo ? (
        <img src={photo.url} alt="" draggable={false} />
      ) : (
        showPlaceholder && <FolderOpen size={25} />
      )}
    </span>
  )
}
