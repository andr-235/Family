import { useEffect, useRef } from 'react'
import type { Account } from '../../api/auth'
import { HttpError } from '../../api/client'
import type { Post } from '../../api/posts'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { usePostDetail } from '../../hooks/usePostPages'
import { PostCard } from './PostCard'
import '../feed/Feed.css'

type Props = {
  token: string
  account: Account
  postId: string
  photoId?: string
  backLabel?: string
  commentsInitiallyOpen?: boolean
  onBack: () => void
  onRefresh?: (postId: string, post: Post | null) => void
}

export function PostDetailScreen({
  token,
  account,
  postId,
  photoId,
  backLabel = 'Назад в фотоархив',
  commentsInitiallyOpen,
  onBack,
  onRefresh,
}: Props) {
  const { data: post, error, isFetching, refetch } = usePostDetail(token, postId)
  const gone = error instanceof HttpError && error.status === 404
  const back = useRef<HTMLButtonElement>(null)

  useEffect(() => back.current?.focus({ preventScroll: true }), [])

  function goBack() {
    if (gone) onRefresh?.(postId, null)
    else if (post) onRefresh?.(postId, post)
    onBack()
  }

  return (
    <main>
      <PageHeader title="Запись" back={{ label: backLabel, onClick: goBack, ref: back }} />
      {!post && (isFetching || !error) && (
        <p className="archive-state" role="status">
          Загружаем запись…
        </p>
      )}
      {error && !isFetching && (
        <div className="archive-state">
          <p role="alert">
            {gone ? 'Эта запись больше недоступна.' : 'Не удалось загрузить запись.'}
          </p>
          {!gone && <Button onClick={() => void refetch()}>Повторить</Button>}
        </div>
      )}
      {post && !gone && (
        <>
          {photoId &&
            !post.attachments.some(
              (item) => item.type === 'photo' && item.photo.id === photoId,
            ) && (
              <p className="archive-state" role="status">
                Выбранного фото больше нет в записи.
              </p>
            )}
          <PostCard
            post={post}
            token={token}
            account={account}
            initialPhotoId={photoId}
            commentsInitiallyOpen={commentsInitiallyOpen}
          />
        </>
      )}
    </main>
  )
}
