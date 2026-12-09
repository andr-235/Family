import { ChevronRight } from 'lucide-react'
import { Button } from '../../components/Button'
import type { usePostSearch } from '../../hooks/usePostSearch'

type Props = {
  search: Pick<
    ReturnType<typeof usePostSearch>,
    'items' | 'loading' | 'error' | 'hasResults' | 'hasMore' | 'retry' | 'loadMore'
  >
  onOpenPost: (id: string) => void
}

const dateLabel = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeZone: 'UTC' })

export function SearchPostsResults({ search, onOpenPost }: Props) {
  const { items, loading, error, hasResults, hasMore, retry, loadMore } = search

  return (
    <section className="search-results" aria-label="Результаты" aria-busy={loading}>
      {loading && (
        <p className="search-note" role="status">
          Ищем записи…
        </p>
      )}
      {error && (
        <div className="search-state">
          <p className="search-note" role="alert">
            Не удалось загрузить результаты.
          </p>
          <Button onClick={retry}>Повторить</Button>
        </div>
      )}
      {!error && hasResults && !loading && items.length === 0 && (
        <p className="search-note" role="status">
          Записей не найдено.
        </p>
      )}
      {items.length > 0 && (
        <ul className="search-result-list">
          {items.map((item) => {
            const day = item.event_date ? `${item.event_date}T00:00:00Z` : item.created_at
            return (
              <li key={item.id}>
                <Button
                  variant="plain"
                  className="search-result"
                  onClick={() => onOpenPost(item.id)}
                >
                  <span>
                    <time dateTime={item.event_date ?? item.created_at}>
                      {dateLabel.format(new Date(day))}
                    </time>
                    <span className="search-result-text">{item.text || 'Запись без текста'}</span>
                  </span>
                  <ChevronRight size={20} aria-hidden="true" />
                </Button>
              </li>
            )
          })}
        </ul>
      )}
      {hasMore && !error && (
        <Button disabled={loading} onClick={loadMore}>
          Ещё записи
        </Button>
      )}
    </section>
  )
}
