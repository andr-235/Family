import { api, bearerHeaders } from './client'
import type { OffsetPage } from './pagination'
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

export async function getAlbumPosts(token: string, albumId: string, offset: number | null, signal: AbortSignal) {
  const { data } = await api.get<OffsetPage<Post>>(
    `/albums/${encodeURIComponent(albumId)}/posts`, {
      headers: bearerHeaders(token), params: { offset: offset ?? undefined }, signal,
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

export type AlbumCandidate = {
  id: string
  text: string | null
  created_at: string
  album: Album | null
  cover: {post_id: string; photo_id: string} | null
}

export async function getAlbumCandidates(token: string, albumId: string, offset: number | null, signal: AbortSignal) {
  const { data } = await api.get<OffsetPage<AlbumCandidate>>(
    `/albums/${encodeURIComponent(albumId)}/candidates`, {
      headers: bearerHeaders(token), params: { offset: offset ?? undefined }, signal,
    },
  )
  return data
}

export async function addAlbumPosts(token: string, albumId: string, postIds: string[], signal: AbortSignal) {
  await api.post(`/albums/${encodeURIComponent(albumId)}/posts`, { post_ids: postIds }, {
    headers: bearerHeaders(token), signal,
  })
}

export async function setAlbumCover(token: string, albumId: string, photoId: string | null, signal: AbortSignal) {
  await api.put(`/albums/${encodeURIComponent(albumId)}/cover`, { photo_id: photoId }, {
    headers: bearerHeaders(token), signal,
  })
}
