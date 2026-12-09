import { api, authenticated } from './client'
import { requireZip } from './media'

export async function getFamilyExport(token: string, signal: AbortSignal) {
  const { data } = await api.get<Blob>('/export.zip', {
    ...authenticated(token, signal),
    responseType: 'blob',
    timeout: 300_000,
  })
  return requireZip(data)
}
