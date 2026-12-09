import { api, bearerHeaders } from './client'

export type HouseholdProfile = {
  id: string
  display_name: string
  avatar_revision: string | null
}

export async function listHouseholdProfiles(token: string, signal: AbortSignal) {
  const { data } = await api.get<HouseholdProfile[]>('/profiles', {
    headers: bearerHeaders(token), signal,
  })
  return data
}

export async function getAvatar(token: string, accountId: string, revision: string, signal: AbortSignal) {
  const { data } = await api.get<Blob>(
    `/profiles/${encodeURIComponent(accountId)}/avatar/${encodeURIComponent(revision)}`,
    { responseType: 'blob', headers: bearerHeaders(token), signal },
  )
  if (data.type !== 'image/jpeg') throw new Error('Не удалось загрузить аватар')
  return data
}

export async function setDisplayName(token: string, name: string | null, signal: AbortSignal) {
  await api.patch('/me/profile', { display_name: name }, { headers: bearerHeaders(token), signal })
}

export async function uploadAvatar(token: string, file: File, signal: AbortSignal) {
  await api.put('/me/avatar', file, {
    headers: { ...bearerHeaders(token), 'Content-Type': 'application/octet-stream' },
    signal,
  })
}

export async function removeAvatar(token: string, signal: AbortSignal) {
  await api.delete('/me/avatar', { headers: bearerHeaders(token), signal })
}
