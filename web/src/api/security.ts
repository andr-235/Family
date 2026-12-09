import { api, authenticated } from './client'

export type ActiveSession = {
  id: string
  created_at: string
  expires_at: string
  current: boolean
}

export async function listSessions(token: string, signal: AbortSignal) {
  const { data } = await api.get<ActiveSession[]>('/auth/sessions', authenticated(token, signal))
  return data
}

export async function changePassword(
  token: string,
  currentPassword: string,
  newPassword: string,
  signal: AbortSignal,
) {
  await api.patch(
    '/auth/password',
    { current_password: currentPassword, new_password: newPassword },
    authenticated(token, signal),
  )
}

export async function revokeOtherSessions(token: string, signal: AbortSignal) {
  await api.delete('/auth/sessions/others', authenticated(token, signal))
}
