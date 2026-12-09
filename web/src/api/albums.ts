import { api, authenticated } from './client'
import type { OffsetPage } from './pagination'
import type { Post } from './posts'

export type Album = {
  id: string
  name: string
  cover?: { post_id: string; photo_id: string } | null
}

export async function listAlbums(token: string, signal: AbortSignal) {
  const { data } = await api.get<Album[]>('/albums', authenticated(token, signal))
  return data
}

export async function createAlbum(token: string, name: string, signal: AbortSignal) {
  const { data } = await api.post<Album>('/albums', { name }, authenticated(token, signal))
  return data
}

export async function updateAlbum(
  token: string,
  albumId: string,
  changes: { name?: string; cover_photo_id?: string | null },
  signal: AbortSignal,
) {
  const { data } = await api.patch<Album>(
    `/albums/${encodeURIComponent(albumId)}`,
    changes,
    authenticated(token, signal),
  )
  return data
}

export async function deleteAlbum(token: string, albumId: string, signal: AbortSignal) {
  await api.delete(`/albums/${encodeURIComponent(albumId)}`, authenticated(token, signal))
}

export async function getAlbumPosts(
  token: string,
  albumId: string,
  offset: number | null,
  signal: AbortSignal,
) {
  const { data } = await api.get<OffsetPage<Post>>(`/albums/${encodeURIComponent(albumId)}/posts`, {
    ...authenticated(token, signal),
    params: { offset: offset ?? undefined },
  })
  return data
}
