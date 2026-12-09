import { ChevronRight, Search } from 'lucide-react'
import type { Account } from '../../api/auth'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { usePostSearch } from '../../hooks/usePostSearch'
import { PostDetailScreen } from '../posts/PostDetailScreen'
import './SearchPosts.css'

type Props = { token: string; account: Account; onBack: () => void }

const dateLabel = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeZone: 'UTC' })

export function SearchPosts({ token, account, onBack }: Props) {
  const {
    form,
    message,
    submitted,
    openPostId,
    setOpenPostId,
    setFilter,
    submit,
    items,
    error,
    albums,
    albumsFailed,
    loading,
    hasResults,
    hasMore,
    markUnavailable,
    retry,
    loadMore,
  } = usePostSearch(token, account.id)

  return openPostId ? (
    <PostDetailScreen
      key={openPostId}
      token={token}
      account={account}
      postId={openPostId}
      backLabel="Назад к поиску"
      onBack={() => setOpenPostId(null)}
      onRefresh={(id, post) => {
        if (!post) markUnavailable(id)
      }}
    />
  ) : (
    <main className="search-posts">
      <PageHeader title="Поиск" back={{ label: 'Назад в ленту', onClick: onBack }} />
      <form
        className="search-form"
        role="search"
        aria-label="Поиск записей"
        onSubmit={(event) => {
          event.preventDefault()
          submit()
        }}
      >
        <label>
          Слова в записи
          <input
            type="search"
            value={form.q}
            maxLength={120}
            autoComplete="off"
            placeholder="Например, лето море"
            onChange={(event) => setFilter('q', event.target.value)}
          />
        </label>
        <div className="search-dates">
          <label>
            Дата с
            <input
              type="date"
              value={form.date_from}
              onChange={(event) => setFilter('date_from', event.target.value)}
            />
          </label>
          <label>
            Дата по
            <input
              type="date"
              value={form.date_to}
              onChange={(event) => setFilter('date_to', event.target.value)}
            />
          </label>
        </div>
        <label>
          Альбом
          <select
            value={form.album_id}
            onChange={(event) => setFilter('album_id', event.target.value)}
          >
            <option value="">Все альбомы</option>
            {albums?.map((album) => (
              <option key={album.id} value={album.id}>
                {album.name}
              </option>
            ))}
          </select>
        </label>
        {albumsFailed && (
          <p className="search-note">
            Список альбомов не загрузился. Можно искать по тексту и дате.
          </p>
        )}
        {message && (
          <p className="search-note" role="alert">
            {message}
          </p>
        )}
        <Button type="submit" className="search-submit">
          <Search size={16} aria-hidden="true" /> Найти
        </Button>
      </form>
      {submitted && (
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
                      onClick={() => setOpenPostId(item.id)}
                    >
                      <span>
                        <time dateTime={item.event_date ?? item.created_at}>
                          {dateLabel.format(new Date(day))}
                        </time>
                        <span className="search-result-text">
                          {item.text || 'Запись без текста'}
                        </span>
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
      )}
    </main>
  )
}
