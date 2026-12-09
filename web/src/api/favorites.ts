import { api, bearerHeaders } from './client'
import type { Post } from './posts'

type FavoritesPage = { items: Post[]; limit: number; offset: number }

export async function getFavoritePosts(token: string, offset: number, signal: AbortSignal) {
  const { data } = await api.get<FavoritesPage>('/me/favorites', {
    params: { limit: 20, offset },
    headers: bearerHeaders(token),
    signal,
  })
  return data
}

export async function getFavoriteIds(token: string, postIds: string[], signal: AbortSignal) {
  const ids = new Set<string>()
  for (let index = 0; index < postIds.length; index += 50) {
    const params = new URLSearchParams()
    for (const id of postIds.slice(index, index + 50)) params.append('post_id', id)
    const { data } = await api.get<string[]>('/me/favorites/state', {
      params, headers: bearerHeaders(token), signal,
    })
    for (const id of data) ids.add(id)
  }
  return ids
}

export async function setPostFavorite(token: string, postId: string, saved: boolean, signal: AbortSignal) {
  await api({
    method: saved ? 'PUT' : 'DELETE',
    url: `/me/favorites/${encodeURIComponent(postId)}`,
    headers: bearerHeaders(token),
    signal,
  })
}
