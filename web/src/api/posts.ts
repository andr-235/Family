import { api } from './client'

export type Photo = { id: string; position: number; url: string }
export type Post = {
  id: string
  author_id: string
  text: string | null
  created_at: string
  photos: Photo[]
}

type FeedPage = { items: Post[]; limit: number; offset: number }

export async function getPosts(token: string, offset: number, signal: AbortSignal) {
  const { data } = await api.get<FeedPage>('/posts', {
    params: { limit: 20, offset },
    headers: { Authorization: `Bearer ${token}` },
    signal,
  })
  return data
}

export async function getPostPhoto(token: string, postId: string, photoId: string, signal: AbortSignal) {
  const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i
  if (!uuid.test(postId) || !uuid.test(photoId)) throw new Error('Некорректный адрес фото')

  const { data } = await api.get<Blob>(`/posts/${postId}/photos/${photoId}`, {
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
