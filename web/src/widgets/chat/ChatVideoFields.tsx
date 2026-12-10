import { RotateCcw, X } from 'lucide-react'
import { Button } from '../../components/Button'
import type { useChatMedia } from '../../hooks/useChatMedia'

type Props = { media: ReturnType<typeof useChatMedia>; disabled: boolean }

export function ChatVideoFields({ media, disabled }: Props) {
  const { video } = media
  const file = video && 'file' in video ? video : null
  return (
    <>
      {video && (
        <div className="chat-video-draft">
          {file && <video src={file.url} muted playsInline preload="metadata" aria-hidden="true" />}
          <div className="chat-video-draft-info">
            <span>{file?.file.name ?? 'Прикреплено видео'}</span>
            {file && !file.uploaded && !file.error && (
              <progress max={100} value={file.progress} aria-label={`Загрузка ${file.file.name}`} />
            )}
            {file?.error && <span role="status">{file.error}</span>}
          </div>
          {file?.error && (
            <Button
              variant="plain"
              disabled={disabled}
              aria-label={`Повторить загрузку ${file.file.name}`}
              onClick={() => media.retry(file.key)}
            >
              <RotateCcw size={17} aria-hidden="true" />
            </Button>
          )}
          <Button
            variant="plain"
            disabled={disabled}
            aria-label="Убрать видео"
            onClick={() => media.remove(video.key)}
          >
            <X size={16} aria-hidden="true" />
          </Button>
        </div>
      )}
    </>
  )
}
