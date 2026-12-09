import { api, bearerHeaders } from './client'

export async function getArchiveZip(token: string, albumId: string | undefined, signal: AbortSignal) {
  const path = albumId ? `/albums/${encodeURIComponent(albumId)}/photos.zip` : '/export.zip'
  const { data } = await api.get<Blob>(path, {
    headers: bearerHeaders(token),
    responseType: 'blob',
    timeout: 300_000,
    signal,
  })
  if (data.type !== 'application/zip') throw new Error('Не удалось получить ZIP')
  return data
}

export async function getSelectedPhotosZip(token: string, photoIds: string[], signal: AbortSignal) {
  const { data } = await api.post<Blob>('/photo-archive/selection.zip', { photo_ids: photoIds }, {
    headers: bearerHeaders(token),
    responseType: 'blob',
    timeout: 300_000,
    signal,
  })
  if (data.type !== 'application/zip') throw new Error('Не удалось получить ZIP')
  return data
}
