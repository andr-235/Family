import axios from 'axios'

export class HttpError extends Error {
  readonly status?: number
  readonly unavailableAttachmentIds: string[]

  constructor(status?: number, unavailableAttachmentIds: string[] = []) {
    super('Ошибка запроса к API')
    this.status = status
    this.unavailableAttachmentIds = unavailableAttachmentIds
  }
}

export function authenticated(
  token: string,
  signal?: AbortSignal,
  headers?: Record<string, string>,
) {
  return { signal, headers: { ...headers, Authorization: `Bearer ${token}` } }
}

const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i

export function uuidPath(base: string, id: string, error: string) {
  if (!uuid.test(id)) throw new Error(error)
  return `${base}/${id}`
}

export const api = axios.create({
  baseURL: '/api/v1',
  allowAbsoluteUrls: false,
  timeout: 10_000,
})

api.interceptors.response.use(undefined, (error: unknown) => {
  if (
    axios.isAxiosError<{ unavailable_photo_ids?: unknown; unavailable_video_id?: unknown }>(error)
  ) {
    const { unavailable_photo_ids: photos, unavailable_video_id: video } =
      error.response?.data ?? {}
    const ids: string[] = Array.isArray(photos)
      ? photos.filter((id): id is string => typeof id === 'string')
      : []
    if (typeof video === 'string') ids.push(video)
    throw new HttpError(error.response?.status, ids)
  }
  throw error
})
