import { api, authenticated } from './client'

export type Session = {
  access_token: string
  expires_at: string
}

export type Account = {
  id: string
  login: string
  role: 'owner' | 'member'
}

export async function signIn(login: string, password: string): Promise<Session> {
  const { data } = await api.post<Session>('/auth/login', { login, password })
  return data
}

export async function getMe(token: string): Promise<Account> {
  const { data } = await api.get<Account>(
    '/me',
    authenticated(token, undefined, { 'Cache-Control': 'no-cache, no-store' }),
  )
  return data
}

export async function signOut(token: string): Promise<void> {
  await api.post('/auth/logout', undefined, {
    ...authenticated(token),
    validateStatus: (status) => status === 401 || (status >= 200 && status < 300),
  })
}
