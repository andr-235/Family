import { Video } from 'lucide-react'
import { Button } from '../../../components/Button'
import type { useNewPost } from '../../../hooks/useNewPost'
import { videoAccept } from '../../../utils/videoFiles'

type Props = {
  composer: Pick<ReturnType<typeof useNewPost>, 'video' | 'busy' | 'chooseVideo' | 'removeVideo'>
}

export function PostVideoField({ composer }: Props) {
  const { video, busy, chooseVideo, removeVideo } = composer

  return (
    <div className="new-post-video">
      <label className="new-post-picker" data-disabled={busy}>
        <input
          className="sr-only"
          type="file"
          accept={videoAccept}
          disabled={busy}
          onChange={chooseVideo}
        />
        <Video aria-hidden="true" size={21} />
        {video ? 'Заменить видео' : 'Добавить видео'}
      </label>
      {video && (
        <div className="new-post-draft">
          <span>{video instanceof File ? video.name : 'Прикреплено видео'}</span>
          <Button
            variant="plain"
            className="new-post-discard"
            disabled={busy}
            onClick={removeVideo}
          >
            Убрать видео
          </Button>
        </div>
      )}
      <p className="new-post-count">Одно видео MP4 или WebM, до 30 секунд и 20 МБ</p>
    </div>
  )
}
