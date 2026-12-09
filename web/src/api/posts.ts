import { api } from './client'

export type Photo = { id: string; position: number; url: string }
export type Post = {
  id: string
  author_id: string
  text: string | null
  created_at: string
  photos: Photo[]
  hearted: boolean
}

export type DeletedPost = {
  id: string
  text: string | null
  deleted_at: string
  restore_until: string
  photo_count: number
}

type FeedPage = { items: Post[]; limit: number; offset: number }

const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i

function postPath(postId: string) {
  if (!uuid.test(postId)) throw new Error('Некорректный адрес записи')
  return `/posts/${postId}`
}

export async function getPosts(token: string, offset: number, signal: AbortSignal) {
  const { data } = await api.get<FeedPage>('/posts', {
    params: { limit: 20, offset },
    headers: { Authorization: `Bearer ${token}` },
    signal,
  })
  return data
}

export async function getPost(token: string, postId: string, signal: AbortSignal) {
  const { data } = await api.get<Post>(postPath(postId), {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  })
  return data
}

export async function setPostHeart(token: string, postId: string, hearted: boolean, signal: AbortSignal) {
  await api({
    method: hearted ? 'PUT' : 'DELETE',
    url: `${postPath(postId)}/heart`,
    headers: { Authorization: `Bearer ${token}` },
    signal,
  })
}

export async function getPostPhoto(token: string, postId: string, photoId: string, signal: AbortSignal) {
  if (!uuid.test(photoId)) throw new Error('Некорректный адрес фото')

  const { data } = await api.get<Blob>(`${postPath(postId)}/photos/${photoId}`, {
    headers: { Authorization: `Bearer ${token}` },
    responseType: 'blob',
    signal,
  })
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(data.type)) {
    throw new Error('Неподдерживаемый тип фото')
  }
  return data
}

export async function createPost(token: string, text: string, photos: File[], signal: AbortSignal) {
  const form = new FormData()
  if (text) form.append('text', text)
  for (const photo of photos) form.append('photos', photo)
  await api.post('/posts', form, {
    headers: { Authorization: `Bearer ${token}` },
    timeout: 120_000,
    signal,
  })
}

export async function updatePost(
  token: string, postId: string, text: string | undefined, photos: (File | { id: string })[] | undefined,
  signal: AbortSignal,
) {
  const form = new FormData()
  if (text !== undefined) form.append('text', text)
  if (photos) {
    let upload = 0
    const order = photos.map((photo) => {
      if (!(photo instanceof File)) return { id: photo.id }
      form.append('photos', photo)
      return { upload: upload++ }
    })
    form.append('photo_order', JSON.stringify(order))
  }
  await api.patch(postPath(postId), form, {
    headers: { Authorization: `Bearer ${token}` },
    timeout: 120_000,
    signal,
  })
}

export async function deletePost(token: string, postId: string, signal: AbortSignal) {
  await api.delete(postPath(postId), { headers: { Authorization: `Bearer ${token}` }, signal })
}

export async function getDeletedPosts(token: string, signal: AbortSignal) {
  const { data } = await api.get<{ items: DeletedPost[] }>('/me/deleted-posts', {
    headers: { Authorization: `Bearer ${token}` }, signal,
  })
  return data.items
}

export async function restorePost(token: string, postId: string, signal: AbortSignal) {
  await api.post(`${postPath(postId)}/restore`, undefined, { headers: { Authorization: `Bearer ${token}` }, signal })
}
