import { api, authenticated } from './client'
import type { OffsetPage } from './pagination'
import type { Post } from './posts'

export async function getFavoritePosts(token: string, offset: number | null, signal: AbortSignal) {
  const { data } = await api.get<OffsetPage<Post>>('/me/favorites', {
    params: { offset: offset ?? undefined },
    ...authenticated(token, signal),
  })
  return data
}

export async function setPostFavorite(
  token: string,
  postId: string,
  saved: boolean,
  signal: AbortSignal,
) {
  await api.put(
    `/me/favorites/${encodeURIComponent(postId)}`,
    { saved },
    authenticated(token, signal),
  )
}
