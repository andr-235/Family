import { api, bearerHeaders } from './client'
import type { Post } from './posts'

export type Album = { id: string; name: string; cover?: { post_id: string; photo_id: string } | null }

export async function listAlbums(token: string, signal: AbortSignal) {
  const { data } = await api.get<Album[]>('/albums', {
    headers: bearerHeaders(token), signal,
  })
  return data
}

export async function createAlbum(token: string, name: string, signal: AbortSignal) {
  const { data } = await api.post<Album>('/albums', { name }, {
    headers: bearerHeaders(token), signal,
  })
  return data
}

export async function renameAlbum(token: string, albumId: string, name: string, signal: AbortSignal) {
  const { data } = await api.patch<Album>(`/albums/${encodeURIComponent(albumId)}`, { name }, {
    headers: bearerHeaders(token), signal,
  })
  return data
}

export async function deleteAlbum(token: string, albumId: string, signal: AbortSignal) {
  await api.delete(`/albums/${encodeURIComponent(albumId)}`, { headers: bearerHeaders(token), signal })
}

export async function getAlbumPosts(token: string, albumId: string, offset: number, signal: AbortSignal) {
  const { data } = await api.get<{ items: Post[]; limit: number; offset: number }>(
    `/albums/${encodeURIComponent(albumId)}/posts`, {
      headers: bearerHeaders(token), params: { offset }, signal,
    },
  )
  return data
}

export async function getPostAlbum(token: string, postId: string, signal: AbortSignal) {
  const { data } = await api.get<{ album_id: string | null }>(
    `/posts/${encodeURIComponent(postId)}/album`, { headers: bearerHeaders(token), signal },
  )
  return data.album_id
}

export async function setPostAlbum(token: string, postId: string, albumId: string | null, signal: AbortSignal) {
  await api.put(`/posts/${encodeURIComponent(postId)}/album`, { album_id: albumId }, {
    headers: bearerHeaders(token), signal,
  })
}
