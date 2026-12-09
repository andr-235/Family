import { api, authenticated } from './client'
import type { OffsetPage } from './pagination'

export type SearchFilters = { q: string; date_from: string; date_to: string; album_id: string }
export type SearchItem = {
  id: string
  text: string | null
  event_date: string | null
  created_at: string
}

export async function searchPosts(
  token: string,
  filters: SearchFilters,
  offset: number | null,
  signal: AbortSignal,
) {
  const params = {
    q: filters.q || undefined,
    date_from: filters.date_from || undefined,
    date_to: filters.date_to || undefined,
    album_id: filters.album_id || undefined,
    offset: offset ?? undefined,
  }
  const { data } = await api.get<OffsetPage<SearchItem>>('/posts/search', {
    ...authenticated(token, signal),
    params,
  })
  return data
}
