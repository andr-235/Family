import axios from 'axios'

export class HttpError extends Error {
  readonly status?: number

  constructor(status?: number) {
    super('Ошибка запроса к API')
    this.status = status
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
  if (axios.isAxiosError(error)) throw new HttpError(error.response?.status)
  throw error
})
