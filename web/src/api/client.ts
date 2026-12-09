import axios from 'axios'

export class HttpError extends Error {
  readonly status?: number

  constructor(status?: number) {
    super('Ошибка запроса к API')
    this.status = status
  }
}

export function bearerHeaders(token: string) {
  return { Authorization: `Bearer ${token}` }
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
