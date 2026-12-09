import { api, bearerHeaders } from './client'

export type NewPost = { id: string; text: string | null; created_at: string }
export type UnreadComment = { id: string; post_id: string; text: string; created_at: string }
export type WhatsNewSummary = { posts: NewPost[]; comments: UnreadComment[] }

export async function getWhatsNew(token: string, signal: AbortSignal) {
  const { data } = await api.get<WhatsNewSummary>('/me/whats-new', {
    headers: bearerHeaders(token),
    signal,
  })
  return data
}

export async function markPostsSeen(token: string, postId: string, signal: AbortSignal) {
  await api.put('/me/whats-new/posts-seen', { through_post_id: postId }, {
    headers: bearerHeaders(token),
    signal,
  })
}
