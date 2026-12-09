import { api, bearerHeaders } from './client'
import type { OffsetPage } from './pagination'
import type { Post } from './posts'

export async function getMemories(token: string, day: string, offset: number | null, signal: AbortSignal) {
  const { data } = await api.get<OffsetPage<Post>>('/memories', {
    params: { day, offset: offset ?? undefined },
    headers: bearerHeaders(token),
    signal,
  })
  return data
}
