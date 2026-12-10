import { useEffect, useRef, useState } from 'react'
import type { ChatPhoto } from '../../api/chat'
import { Button } from '../../components/Button'
import { PhotoViewer } from '../../components/PhotoViewer'
import { StoredPhotoPreview } from '../../components/StoredPhotoPreview'

type Props = { token: string; photos: ChatPhoto[] }

export function ChatPhotoGroup({ token, photos }: Props) {
  const panel = useRef<HTMLDialogElement>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const index = photos.findIndex(({ id }) => id === selected)
  const visible = photos.slice(0, 4)
  const hiddenCount = photos.length - visible.length

  useEffect(() => {
    if (selected !== null && index < 0) panel.current?.close()
  }, [selected, index])

  return (
    <div className="chat-photo-group" data-count={visible.length}>
      {visible.map(({ id }, position) => (
        <Button
          key={id}
          variant="plain"
          aria-haspopup="dialog"
          aria-label={`Открыть фото ${position + 1} из ${photos.length}`}
          className="chat-photo-tile"
          onClick={() => {
            setSelected(id)
            panel.current?.showModal()
          }}
        >
          <StoredPhotoPreview token={token} photoId={id} alt="" />
          {position === visible.length - 1 && hiddenCount > 0 && (
            <span className="chat-photo-more" aria-hidden="true">
              +{hiddenCount}
            </span>
          )}
        </Button>
      ))}
      <PhotoViewer
        dialog={panel}
        token={token}
        photos={photos}
        index={index < 0 ? null : index}
        onMove={(step) => setSelected(photos[index + step]?.id ?? selected)}
        onClose={() => setSelected(null)}
      />
    </div>
  )
}
