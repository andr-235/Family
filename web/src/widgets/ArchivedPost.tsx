import { ChevronLeft } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Account } from '../api/auth'
import { HttpError } from '../api/client'
import { getPost } from '../api/posts'
import type { Post } from '../api/posts'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { PostCard } from './PostCard'
import './Feed.css'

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

type Result = { post: Post } | { error: 'gone' | 'unavailable' }

export function ArchivedPost({
  token, account, postId, photoId, backLabel = 'Назад в фотоархив', commentsInitiallyOpen, onBack, onRefresh,
}: Props) {
  const [result, setResult] = useState<Result | null>(null)
  const [attempt, setAttempt] = useState(0)
  const back = useRef<HTMLButtonElement>(null)

  useEffect(() => back.current?.focus({ preventScroll: true }), [])

  useEffect(() => {
    const controller = new AbortController()
    void getPost(token, postId, controller.signal).then((post) => {
      if (!controller.signal.aborted) setResult({ post })
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return
      setResult({ error: error instanceof HttpError && error.status === 404 ? 'gone' : 'unavailable' })
    })
    return () => controller.abort()
  }, [token, postId, attempt])

  function goBack() {
    if (result && 'post' in result) onRefresh?.(postId, result.post)
    if (result && 'error' in result && result.error === 'gone') onRefresh?.(postId, null)
    onBack()
  }

  return (
    <main>
      <PageHeader title="Запись" leading={
        <Button ref={back} variant="plain" aria-label={backLabel} onClick={goBack}>
          <ChevronLeft size={22} aria-hidden="true" />
        </Button>
      } />
      {!result && <p className="archive-state" role="status">Загружаем запись…</p>}
      {result && 'error' in result && (
        <div className="archive-state">
          <p role="alert">{result.error === 'gone' ? 'Эта запись больше недоступна.' : 'Не удалось загрузить запись.'}</p>
          {result.error === 'unavailable' && (
            <Button onClick={() => { setResult(null); setAttempt((value) => value + 1) }}>Повторить</Button>
          )}
        </div>
      )}
      {result && 'post' in result && (
        <>
          {photoId && !result.post.photos.some((photo) => photo.id === photoId) && (
            <p className="archive-state" role="status">Выбранного фото больше нет в записи.</p>
          )}
          <PostCard post={result.post} token={token}
            author={result.post.author_id === account.id ? account.login : 'Участник семьи'}
            accountId={account.id} initialPhotoId={photoId} commentsInitiallyOpen={commentsInitiallyOpen} />
        </>
      )}
    </main>
  )
}
