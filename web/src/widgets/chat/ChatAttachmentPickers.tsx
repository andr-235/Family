import { Paperclip, Video } from 'lucide-react'
import type { useChatMedia } from '../../hooks/useChatMedia'
import { photoAccept, photoLimit } from '../../utils/photoFiles'
import { videoAccept } from '../../utils/videoFiles'

type Props = { media: ReturnType<typeof useChatMedia>; disabled: boolean }

export function ChatAttachmentPickers({ media, disabled }: Props) {
  const options = [
    {
      kind: 'photo',
      label: 'Добавить фото',
      Icon: Paperclip,
      accept: photoAccept,
      multiple: true,
      blocked: Boolean(media.video) || media.photos.length >= photoLimit,
    },
    {
      kind: 'video',
      label: media.video ? 'Заменить видео' : 'Добавить видео',
      Icon: Video,
      accept: videoAccept,
      multiple: false,
      blocked: media.photos.length > 0,
    },
  ] as const

  return (
    <>
      {options.map(({ kind, label, Icon, accept, multiple, blocked }) => (
        <label key={kind} className="chat-photo-picker" data-disabled={disabled || blocked}>
          <input
            className="sr-only"
            type="file"
            accept={accept}
            multiple={multiple}
            disabled={disabled || blocked}
            onChange={(event) => {
              const files = Array.from(event.currentTarget.files ?? [])
              event.currentTarget.value = ''
              media.add(files, kind)
            }}
          />
          <Icon size={21} aria-hidden="true" />
          <span className="sr-only">{label}</span>
        </label>
      ))}
    </>
  )
}
