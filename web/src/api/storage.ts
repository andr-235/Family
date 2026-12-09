import { api, bearerHeaders } from './client'

export type OriginalStorageUsage = {
  photos_bytes: number
  videos_bytes: number
  total_bytes: number
  pending_cleanup_bytes: number
}

export async function getStorageUsage(token: string, signal: AbortSignal) {
  const { data } = await api.get<OriginalStorageUsage>('/storage/usage', {
    headers: bearerHeaders(token),
    signal,
  })
  return data
}
