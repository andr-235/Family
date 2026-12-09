import { api, bearerHeaders } from './client'
import type { Album } from './albums'
import type { OffsetPage } from './pagination'

export type Photo = { id: string; position: number; url: string; sha256: string | null; content_type: string }
export type PostVideo = { id: string; url: string; content_type: string; size_bytes: number; duration_ms: number }
export type Post = {
  id: string
  album?: Album
  author_id: string
  text: string | null
  event_date: string | null
  created_at: string
  photos: Photo[]
  video?: PostVideo | null
  hearted: boolean
  pinned: boolean
  unread_comment_id: string | null
}

export type PostComment = { id: string; author_id: string; text: string; created_at: string; reply_to_id: string | null }

export type DeletedPost = {
  id: string
  text: string | null
  deleted_at: string
  restore_until: string
  photo_count: number
}

type FeedPage = (OffsetPage<Post> | { items: Post[]; next_cursor: string | null }) & { albums_by_post?: Record<string, Album> }

const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i

function postPath(postId: string) {
  if (!uuid.test(postId)) throw new Error('Некорректный адрес записи')
  return `/posts/${postId}`
}

export async function getPosts(token: string, offset: number | null, signal: AbortSignal, { archive = false, archiveMonth = '', cursor }: { archive?: boolean; archiveMonth?: string; cursor?: string | null } = {}) {
  const { data } = await api.get<FeedPage>('/posts', {
    params: {
      offset: offset ?? undefined,
      pagination: cursor === undefined ? undefined : 'cursor', cursor: cursor ?? undefined,
      archive: archive || undefined, archive_month: archiveMonth || undefined,
    },
    headers: bearerHeaders(token),
    signal,
  })
  const albums = data.albums_by_post
  return {
    items: albums ? data.items.map((post) => ({ ...post, album: albums[post.id] })) : data.items,
    next: 'next_cursor' in data ? data.next_cursor : data.next_offset,
  }
}

export async function getPost(token: string, postId: string, signal: AbortSignal) {
  const { data } = await api.get<Post>(postPath(postId), {
    headers: bearerHeaders(token),
    signal,
  })
  return data
}

export async function setPostHeart(token: string, postId: string, hearted: boolean, signal: AbortSignal) {
  await api({
    method: hearted ? 'PUT' : 'DELETE',
    url: `${postPath(postId)}/heart`,
    headers: bearerHeaders(token),
    signal,
  })
}

export async function getPostComments(token: string, postId: string, signal: AbortSignal) {
  const { data } = await api.get<PostComment[]>(`${postPath(postId)}/comments`, {
    headers: bearerHeaders(token), signal,
  })
  return data
}

export async function createComment(
  token: string, postId: string, text: string, signal: AbortSignal, replyToId: string | null,
) {
  const { data } = await api.post<PostComment>(`${postPath(postId)}/comments`, {
    text, reply_to_id: replyToId,
  }, {
    headers: bearerHeaders(token), signal,
  })
  return data
}

export async function markCommentsRead(token: string, postId: string, throughId: string, signal: AbortSignal) {
  if (!uuid.test(throughId)) throw new Error('Некорректный адрес комментария')
  await api.put(`${postPath(postId)}/comments/${throughId}/read`, undefined, {
    headers: bearerHeaders(token), signal,
  })
}

export async function updateComment(token: string, postId: string, commentId: string, text: string, signal: AbortSignal) {
  if (!uuid.test(commentId)) throw new Error('Некорректный адрес комментария')
  const { data } = await api.patch<PostComment>(`${postPath(postId)}/comments/${commentId}`, { text }, {
    headers: bearerHeaders(token), signal,
  })
  return data
}

export async function deleteComment(token: string, postId: string, commentId: string, signal: AbortSignal) {
  if (!uuid.test(commentId)) throw new Error('Некорректный адрес комментария')
  await api.delete(`${postPath(postId)}/comments/${commentId}`, {
    headers: bearerHeaders(token), signal,
  })
}

export async function getPostPhoto(token: string, postId: string, photoId: string, signal: AbortSignal) {
  if (!uuid.test(photoId)) throw new Error('Некорректный адрес фото')

  const { data } = await api.get<Blob>(`${postPath(postId)}/photos/${photoId}`, {
    headers: bearerHeaders(token),
    responseType: 'blob',
    signal,
  })
  if (!['image/jpeg', 'image/png', 'image/webp', 'image/heif', 'image/heic'].includes(data.type)) {
    throw new Error('Неподдерживаемый тип фото')
  }
  return data
}

export async function getPostPhotoDisplay(token: string, postId: string, photoId: string, signal: AbortSignal) {
  if (!uuid.test(photoId)) throw new Error('Некорректный адрес фото')
  const { data } = await api.get<Blob>(`${postPath(postId)}/photos/${photoId}/display`, {
    headers: bearerHeaders(token), responseType: 'blob', signal,
  })
  if (data.type !== 'image/jpeg') throw new Error('Неподдерживаемый тип фото')
  return data
}

export async function getPostPhotoPreview(token: string, postId: string, photoId: string, signal: AbortSignal) {
  if (!uuid.test(photoId)) throw new Error('Некорректный адрес фото')
  const { data } = await api.get<Blob>(`${postPath(postId)}/photos/${photoId}/preview`, {
    headers: bearerHeaders(token),
    responseType: 'blob',
    signal,
  })
  if (data.type !== 'image/jpeg') throw new Error('Не удалось получить превью фото')
  return data
}

export async function getPostVideo(token: string, postId: string, videoId: string, signal: AbortSignal) {
  if (!uuid.test(videoId)) throw new Error('Некорректный адрес видео')
  const { data } = await api.get<Blob>(`${postPath(postId)}/videos/${videoId}`, {
    headers: bearerHeaders(token), responseType: 'blob', timeout: 120_000, signal,
  })
  if (!['video/mp4', 'video/webm'].includes(data.type)) throw new Error('Неподдерживаемый тип видео')
  return data
}

export async function createPost(
  token: string, text: string, photos: File[], signal: AbortSignal,
  eventDate?: string, onUploadProgress?: (loaded: number, total?: number) => void, video?: File,
) {
  const form = new FormData()
  if (text) form.append('text', text)
  if (eventDate) form.append('event_date', eventDate)
  for (const photo of photos) form.append('photos', photo)
  if (video) form.append('video', video)
  await api.post('/posts', form, {
    headers: bearerHeaders(token),
    timeout: 120_000,
    signal,
    onUploadProgress: onUploadProgress && (({ loaded, total }) => onUploadProgress(loaded, total)),
  })
}

export async function updatePost(
  token: string, postId: string, text: string | undefined, photos: (File | { id: string })[] | undefined,
  signal: AbortSignal, eventDate?: string, onUploadProgress?: (loaded: number, total?: number) => void,
  video?: File | null,
) {
  const form = new FormData()
  if (text !== undefined) form.append('text', text)
  if (eventDate !== undefined) form.append('event_date', eventDate)
  if (photos) {
    let upload = 0
    const order = photos.map((photo) => {
      if (!(photo instanceof File)) return { id: photo.id }
      form.append('photos', photo)
      return { upload: upload++ }
    })
    form.append('photo_order', JSON.stringify(order))
  }
  if (video) form.append('video', video)
  else if (video === null) form.append('remove_video', 'true')
  const { data } = await api.patch<Post>(postPath(postId), form, {
    headers: bearerHeaders(token),
    timeout: 120_000,
    signal,
    onUploadProgress: onUploadProgress && (({ loaded, total }) => onUploadProgress(loaded, total)),
  })
  return data
}

export async function setPostPin(token: string, postId: string, enabled: boolean, signal: AbortSignal) {
  await api({
    method: enabled ? 'PUT' : 'DELETE',
    url: `${postPath(postId)}/pin`,
    headers: bearerHeaders(token),
    signal,
  })
}

export async function deletePost(token: string, postId: string, signal: AbortSignal) {
  await api.delete(postPath(postId), { headers: bearerHeaders(token), signal })
}

export async function getDeletedPosts(token: string, signal: AbortSignal) {
  const { data } = await api.get<{ items: DeletedPost[] }>('/me/deleted-posts', {
    headers: bearerHeaders(token), signal,
  })
  return data.items
}

export async function restorePost(token: string, postId: string, signal: AbortSignal) {
  await api.post(`${postPath(postId)}/restore`, undefined, { headers: bearerHeaders(token), signal })
}

export async function getPostPhotoZip(token: string, postId: string, signal: AbortSignal) {
  const { data } = await api.get<Blob>(`${postPath(postId)}/photos.zip`, {
    headers: bearerHeaders(token),
    responseType: 'blob',
    timeout: 120_000,
    signal,
  })
  if (data.type !== 'application/zip') throw new Error('Не удалось получить ZIP')
  return data
}
