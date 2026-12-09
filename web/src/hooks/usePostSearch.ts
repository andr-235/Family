import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { listAlbums } from '../api/albums'
import { searchPosts, type SearchFilters } from '../api/search'

const emptyFilters: SearchFilters = { q: '', date_from: '', date_to: '', album_id: '' }

export function usePostSearch(token: string, accountId: string) {
  const [form, setForm] = useState(emptyFilters)
  const [submitted, setSubmitted] = useState<SearchFilters | null>(null)
  const [openPostId, setOpenPostId] = useState<string | null>(null)
  const [unavailable, setUnavailable] = useState<string[]>([])
  const [message, setMessage] = useState('')
  const albums = useQuery({
    queryKey: ['search-albums', accountId],
    queryFn: ({ signal }) => listAlbums(token, signal),
    retry: false,
    gcTime: 0,
    networkMode: 'always',
  })
  const results = useInfiniteQuery({
    queryKey: ['search-posts', accountId, submitted],
    initialPageParam: null as number | null,
    queryFn: ({ pageParam, signal }) =>
      searchPosts(token, submitted ?? emptyFilters, pageParam, signal),
    getNextPageParam: (last) => last.next_offset,
    enabled: submitted !== null,
    retry: false,
    gcTime: 0,
    networkMode: 'always',
  })
  const items = [
    ...new Map(
      results.data?.pages.flatMap((page) => page.items.map((item) => [item.id, item] as const)),
    ).values(),
  ].filter((item) => !unavailable.includes(item.id))
  const error = results.isError && !results.isFetching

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
      if (JSON.stringify(next) === JSON.stringify(submitted)) void results.refetch()
      else setSubmitted(next)
    }
  }

  return {
    form,
    message,
    submitted,
    openPostId,
    setOpenPostId,
    setFilter,
    submit,
    items,
    error,
    albums: albums.data,
    albumsFailed: albums.isError,
    loading: results.isFetching,
    hasResults: results.data !== undefined,
    hasMore: results.hasNextPage,
    markUnavailable: (id: string) => setUnavailable((previous) => [...previous, id]),
    retry: () =>
      void (results.isFetchNextPageError
        ? results.fetchNextPage({ cancelRefetch: false })
        : results.refetch()),
    loadMore: () => void results.fetchNextPage({ cancelRefetch: false }),
  }
}
