import { api, bearerHeaders } from './client'

export type SearchFilters = { q: string; date_from: string; date_to: string; album_id: string }
export type SearchItem = { id: string; text: string | null; event_date: string | null; created_at: string }

type SearchPage = { items: SearchItem[]; offset: number; limit: number; has_more: boolean }

export async function searchPosts(token: string, filters: SearchFilters, offset: number, signal: AbortSignal) {
  const params = {
    q: filters.q || undefined,
    date_from: filters.date_from || undefined,
    date_to: filters.date_to || undefined,
    album_id: filters.album_id || undefined,
    offset,
  }
  const { data } = await api.get<SearchPage>('/search/posts', {
    headers: bearerHeaders(token), params, signal,
  })
  return data
}
