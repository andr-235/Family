import { api, authenticated } from './client'

export type Invitation = { invite_url: string; expires_at: string }

export async function issueInvitation(token: string, signal: AbortSignal) {
  const { data } = await api.post<Invitation>(
    '/invitations',
    undefined,
    authenticated(token, signal),
  )
  return data
}

export async function acceptInvitation(
  token: string,
  login: string,
  password: string,
  signal: AbortSignal,
) {
  await api.post('/invitations/accept', { token, login, password }, { signal })
}
