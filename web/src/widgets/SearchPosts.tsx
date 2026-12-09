import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { useState } from 'react'
import { listAlbums } from '../api/albums'
import type { Account } from '../api/auth'
import { searchPosts } from '../api/search'
import type { SearchFilters } from '../api/search'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { ArchivedPost } from './ArchivedPost'
import './SearchPosts.css'

type Props = { token: string; account: Account; onBack: () => void }

const emptyFilters: SearchFilters = { q: '', date_from: '', date_to: '', album_id: '' }
const dateLabel = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeZone: 'UTC' })

export function SearchPosts({ token, account, onBack }: Props) {
  const [form, setForm] = useState(emptyFilters)
  const [submitted, setSubmitted] = useState<SearchFilters | null>(null)
  const [openPostId, setOpenPostId] = useState<string | null>(null)
  const [unavailable, setUnavailable] = useState<string[]>([])
  const [message, setMessage] = useState('')
  const albums = useQuery({
    queryKey: ['search-albums', account.id],
    queryFn: ({ signal }) => listAlbums(token, signal),
    retry: false,
    gcTime: 0,
    networkMode: 'always',
  })
  const results = useInfiniteQuery({
    queryKey: ['search-posts', account.id, submitted],
    initialPageParam: 0,
    queryFn: ({ pageParam, signal }) => searchPosts(token, submitted ?? emptyFilters, pageParam, signal),
    getNextPageParam: (last) => last.has_more ? last.offset + last.limit : undefined,
    enabled: submitted !== null,
    retry: false,
    gcTime: 0,
    networkMode: 'always',
  })
  const items = [...new Map(
    results.data?.pages.flatMap((page) => page.items.map((item) => [item.id, item] as const)),
  ).values()].filter((item) => !unavailable.includes(item.id))
  const error = results.isFetchNextPageError || (results.isError && !results.data)

  function setFilter(key: keyof SearchFilters, value: string) {
    setForm((current) => ({ ...current, [key]: value }))
    setMessage('')
  }

  function submit() {
    const next = { ...form, q: form.q.trim() }
    if (!Object.values(next).some(Boolean)) {
      setMessage('Укажи слово, дату или альбом.')
    } else if (next.q.split(/\s+/u).length > 8) {
      setMessage('Введи не больше восьми слов.')
    } else if (next.date_from && next.date_to && next.date_from > next.date_to) {
      setMessage('Начало периода не может быть позже его окончания.')
    } else {
      setMessage('')
      setUnavailable([])
      if (JSON.stringify(next) === JSON.stringify(submitted)) void results.refetch()
      else setSubmitted(next)
    }
  }

  if (openPostId) {
    return <ArchivedPost key={openPostId} token={token} account={account} postId={openPostId}
      backLabel="Назад к поиску" onBack={() => setOpenPostId(null)}
      onRefresh={(id, post) => {
        if (!post) setUnavailable((previous) => [...previous, id])
      }} />
  }

  return (
    <main className="search-posts">
      <PageHeader title="Поиск" leading={
        <Button variant="plain" aria-label="Назад в ленту" onClick={onBack}>
          <ChevronLeft size={22} aria-hidden="true" />
        </Button>
      } />
      <form className="search-form" role="search" aria-label="Поиск записей" onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}>
        <label>Слова в записи
          <input type="search" value={form.q} maxLength={120} autoComplete="off"
            placeholder="Например, лето море" onChange={(event) => setFilter('q', event.target.value)} />
        </label>
        <div className="search-dates">
          <label>Дата с
            <input type="date" value={form.date_from} onChange={(event) => setFilter('date_from', event.target.value)} />
          </label>
          <label>Дата по
            <input type="date" value={form.date_to} onChange={(event) => setFilter('date_to', event.target.value)} />
          </label>
        </div>
        <label>Альбом
          <select value={form.album_id} onChange={(event) => setFilter('album_id', event.target.value)}>
            <option value="">Все альбомы</option>
            {albums.data?.map((album) => <option key={album.id} value={album.id}>{album.name}</option>)}
          </select>
        </label>
        {albums.isError && <p className="search-note">Список альбомов не загрузился. Можно искать по тексту и дате.</p>}
        {message && <p className="search-note" role="alert">{message}</p>}
        <Button type="submit" className="search-submit"><Search size={16} aria-hidden="true" /> Найти</Button>
      </form>
      {submitted && (
        <section className="search-results" aria-label="Результаты" aria-busy={results.isFetching}>
          {results.isFetching && <p className="search-note" role="status">Ищем записи…</p>}
          {error && (
            <div className="search-state">
              <p className="search-note" role="alert">Не удалось загрузить результаты.</p>
              <Button onClick={() => void (results.isFetchNextPageError ? results.fetchNextPage() : results.refetch())}>
                Повторить
              </Button>
            </div>
          )}
          {!error && results.data && !results.isFetching && items.length === 0 && (
            <p className="search-note" role="status">Записей не найдено.</p>
          )}
          {items.length > 0 && (
            <ul className="search-result-list">
              {items.map((item) => {
                const day = item.event_date ? `${item.event_date}T00:00:00Z` : item.created_at
                const chars = Array.from(item.text ?? '')
                const title = chars.length > 150 ? chars.slice(0, 150).join('') + '…' : item.text
                return <li key={item.id}>
                  <Button variant="plain" className="search-result" onClick={() => setOpenPostId(item.id)}>
                    <span>
                      <time dateTime={item.event_date ?? item.created_at}>{dateLabel.format(new Date(day))}</time>
                      <span className="search-result-text">{title || 'Запись без текста'}</span>
                    </span>
                    <ChevronRight size={20} aria-hidden="true" />
                  </Button>
                </li>
              })}
            </ul>
          )}
          {results.hasNextPage && !error && (
            <Button disabled={results.isFetching} onClick={() => void results.fetchNextPage({ cancelRefetch: false })}>
              Ещё записи
            </Button>
          )}
        </section>
      )}
    </main>
  )
}
