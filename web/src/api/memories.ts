import { api, bearerHeaders } from './client'
import type { FeedPage } from './posts'

export async function getMemories(token: string, day: string, offset: number, signal: AbortSignal) {
  const { data } = await api.get<FeedPage>('/memories', {
    params: { day, offset },
    headers: bearerHeaders(token),
    signal,
  })
  return data
}
