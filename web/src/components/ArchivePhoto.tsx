import { ImageOff } from 'lucide-react'
import { usePostPhoto } from '../hooks/usePostPhoto'

type Props = {
  token: string
  postId: string
  photoId: string
  label: string
  onOpen: (button: HTMLButtonElement) => void
}

export function ArchivePhoto({ token, postId, photoId, label, onOpen }: Props) {
  const { frame, photo } = usePostPhoto(token, postId, photoId, 'preview')
  return (
    <div ref={frame}>
      <button type="button" className="archive-photo" aria-label={label}
        onClick={(event) => onOpen(event.currentTarget)}>
        {photo && ('url' in photo
          ? <img src={photo.url} alt="" draggable={false} />
          : <ImageOff size={20} aria-hidden="true" />)}
      </button>
    </div>
  )
}
