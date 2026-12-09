import { Button } from '../../components/Button'
import type { usePostPages } from '../../hooks/usePostPages'

type Props = {
  page: Pick<
    ReturnType<typeof usePostPages>,
    | 'posts'
    | 'status'
    | 'hasLoaded'
    | 'loadingMore'
    | 'moreFailed'
    | 'hasMore'
    | 'retry'
    | 'showMore'
  >
  onNewPost: () => void
}

export function FeedStatus({ page, onNewPost }: Props) {
  const { posts, status, hasLoaded, loadingMore, moreFailed, hasMore, retry, showMore } = page
  const empty = posts.length === 0

  return (
    <div className="feed-state">
      {!hasLoaded && status === 'loading' && (
        <div className="feed-loading" role="status" aria-label="Загружаем записи…">
          {[0, 1].map((item) => (
            <div key={item} className="feed-skeleton" aria-hidden="true">
              <div className="feed-skeleton-meta">
                <span />
                <span />
              </div>
              <div className="feed-skeleton-photo" />
              <div className="feed-skeleton-caption" />
            </div>
          ))}
        </div>
      )}
      {loadingMore && <p role="status">Загружаем ещё записи…</p>}
      {status === 'error' && (
        <>
          <p role="alert">
            {moreFailed ? 'Не удалось загрузить следующие записи.' : 'Не удалось загрузить ленту.'}
          </p>
          <Button onClick={retry}>Повторить</Button>
        </>
      )}
      {status === 'ready' && empty && (
        <>
          <p>Пока нет записей. Здесь будут ваши семейные фото и истории.</p>
          <Button onClick={onNewPost}>Создать первую запись</Button>
        </>
      )}
      {status === 'ready' && hasMore && <Button onClick={showMore}>Ещё записи</Button>}
    </div>
  )
}
