import { api, authenticated, uuidPath } from './client'
import { uploadMedia } from './media'

export type UploadedVideo = { video_id: string; expires_at: string }

export async function uploadVideo(
  token: string,
  file: File,
  signal: AbortSignal | undefined,
  onProgress: (loaded: number, total?: number) => void,
) {
  return uploadMedia<UploadedVideo>('/videos', token, file, signal, onProgress)
}

export async function cancelVideoUpload(token: string, videoId: string) {
  await api.delete(
    uuidPath('/videos/uploads', videoId, 'Некорректный адрес видео'),
    authenticated(token),
  )
}

export async function getVideo(token: string, videoId: string, signal: AbortSignal) {
  const { data } = await api.get<Blob>(uuidPath('/videos', videoId, 'Некорректный адрес видео'), {
    ...authenticated(token, signal),
    responseType: 'blob',
    timeout: 120_000,
  })
  if (!['video/mp4', 'video/webm'].includes(data.type))
    throw new Error('Неподдерживаемый тип видео')
  return data
}
