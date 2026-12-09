import { api, authenticated } from './client'

export type LikeType = 'like' | 'laugh' | 'wow' | 'sad'

export async function setPostLike(
  token: string,
  postId: string,
  type: LikeType | null,
  signal: AbortSignal,
) {
  const path = `/likes/posts/${encodeURIComponent(postId)}`
  const options = authenticated(token, signal)
  if (type === null) await api.delete(path, options)
  else await api.put(path, { type }, options)
}
