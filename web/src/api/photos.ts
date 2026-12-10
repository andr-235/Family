import { api, authenticated, uuidPath } from './client'
import { requireZip, uploadMedia } from './media'
import type { OffsetPage } from './pagination'
import type { Post } from './posts'

export type UploadedPhoto = { photo_id: string; expires_at: string }

export async function uploadPhoto(
  token: string,
  file: File,
  signal: AbortSignal | undefined,
  onProgress: (loaded: number, total?: number) => void,
) {
  return uploadMedia<UploadedPhoto>('/photos', token, file, signal, onProgress)
}

export async function cancelPhotoUpload(token: string, photoId: string) {
  await api.delete(
    uuidPath('/photos/uploads', photoId, 'Некорректный адрес фото'),
    authenticated(token),
  )
}

export async function getPhotoArchive(
  token: string,
  offset: number | null,
  signal: AbortSignal,
  month: string,
) {
  const { data } = await api.get<OffsetPage<Post>>('/photo-archive', {
    params: { offset: offset ?? undefined, month: month || undefined },
    ...authenticated(token, signal),
  })
  return { items: data.items, next: data.next_offset }
}

export async function getPhoto(
  token: string,
  photoId: string,
  signal: AbortSignal,
  variant: 'original' | 'preview' | 'display' = 'original',
) {
  const { data } = await api.get<Blob>(uuidPath('/photos', photoId, 'Некорректный адрес фото'), {
    params: variant === 'original' ? undefined : { variant },
    ...authenticated(token, signal),
    responseType: 'blob',
  })
  const types =
    variant === 'original'
      ? ['image/jpeg', 'image/png', 'image/webp', 'image/heif', 'image/heic']
      : ['image/jpeg']
  if (!types.includes(data.type)) throw new Error('Неподдерживаемый тип фото')
  return data
}

type PhotoZipSource =
  | { post_id: string; album_id?: never; photo_ids?: never }
  | { album_id: string; post_id?: never; photo_ids?: never }
  | { photo_ids: string[]; post_id?: never; album_id?: never }

export async function getPhotoZip(token: string, source: PhotoZipSource, signal: AbortSignal) {
  const { data } = await api.post<Blob>('/photos/zip', source, {
    ...authenticated(token, signal),
    responseType: 'blob',
    timeout: source.post_id ? 120_000 : 300_000,
  })
  return requireZip(data)
}
