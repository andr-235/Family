import { Play } from 'lucide-react'
import type { PostVideo } from '../../../api/posts'
import { usePostVideo } from '../../../hooks/usePostVideo'
import { Button } from '../../../components/Button'
import './PostVideoPlayer.css'

type Props = { token: string; video: PostVideo }

export function PostVideoPlayer({ token, video }: Props) {
  const { url, loading, failed, load } = usePostVideo(token, video.id)
  return url ? (
    <video
      className="post-video-player"
      controls
      playsInline
      src={url}
      aria-label="Видео в записи"
    />
  ) : (
    <div className="post-video-placeholder">
      <Button variant="plain" disabled={loading} onClick={load}>
        <Play aria-hidden="true" size={18} />
        {loading ? 'Загружаем видео…' : failed ? 'Повторить загрузку' : 'Загрузить видео'}
      </Button>
      <span>{Math.ceil(video.duration_ms / 1000)} сек.</span>
      {failed && <p role="status">Не удалось загрузить видео.</p>}
    </div>
  )
}
