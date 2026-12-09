import { Check, ImageOff } from 'lucide-react'
import { Button } from '../../components/Button'
import { usePhoto } from '../../hooks/usePhoto'

type Props = {
  token: string
  photoId: string
  label: string
  selected?: boolean
  disabled?: boolean
  onOpen: (button: HTMLButtonElement) => void
}

export function ArchivePhoto({ token, photoId, label, selected, disabled, onOpen }: Props) {
  const { frame, photo } = usePhoto(token, photoId, 'preview')
  return (
    <div ref={frame}>
      <Button
        variant="plain"
        className="archive-photo"
        aria-label={label}
        aria-pressed={selected}
        disabled={disabled}
        onClick={(event) => onOpen(event.currentTarget)}
      >
        {photo &&
          ('url' in photo ? (
            <img src={photo.url} alt="" draggable={false} />
          ) : (
            <ImageOff size={20} aria-hidden="true" />
          ))}
        {selected !== undefined && (
          <span className="archive-photo-marker" aria-hidden="true">
            {selected && <Check size={16} />}
          </span>
        )}
      </Button>
    </div>
  )
}
