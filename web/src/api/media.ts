import { api, authenticated } from './client'

export async function uploadMedia<T>(
  path: '/photos' | '/videos',
  token: string,
  file: File,
  signal: AbortSignal | undefined,
  onProgress: (loaded: number, total?: number) => void,
): Promise<T> {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post<T>(path, form, {
    ...authenticated(token, signal),
    timeout: 120_000,
    onUploadProgress: ({ loaded, total }) => onProgress(loaded, total),
  })
  return data
}

export function requireZip(data: Blob) {
  if (data.type !== 'application/zip') throw new Error('Не удалось получить ZIP')
  return data
}
