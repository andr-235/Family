import { Play } from 'lucide-react'
import { useVideoPlayback } from '../hooks/useVideoPlayback'
import { Button } from './Button'
import './InlineVideoPlayer.css'

type Props = {
  token: string
  video: { id: string; duration_ms: number | null }
  label: string
  startOnClick?: boolean
}

export function InlineVideoPlayer({ token, video, label, startOnClick = false }: Props) {
  const { url, loading, failed, load, playbackFailed } = useVideoPlayback(token, video.id)
  return url ? (
    <video
      className="inline-video-player"
      controls
      playsInline
      autoPlay={startOnClick}
      src={url}
      aria-label={label}
      onError={playbackFailed}
    />
  ) : (
    <div className="inline-video-placeholder">
      <Button variant="plain" disabled={loading} onClick={load}>
        <Play aria-hidden="true" size={18} />
        {loading
          ? 'Загружаем видео…'
          : failed
            ? 'Повторить загрузку'
            : startOnClick
              ? 'Воспроизвести видео'
              : 'Загрузить видео'}
      </Button>
      {video.duration_ms !== null && <span>{Math.ceil(video.duration_ms / 1000)} сек.</span>}
      {failed && <p role="status">Не удалось загрузить видео.</p>}
    </div>
  )
}
