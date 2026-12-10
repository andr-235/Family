import { api, authenticated } from './client'

type PushStatus = { public_key: string | null; subscribed: boolean }

export async function getPushStatus(token: string, signal: AbortSignal) {
  return (await api.get<PushStatus>('/chat/push', authenticated(token, signal))).data
}

export async function registerPush(
  token: string,
  subscription: PushSubscription,
  signal?: AbortSignal,
) {
  const { endpoint, keys } = subscription.toJSON()
  await api.put('/chat/push', { endpoint, keys }, authenticated(token, signal))
}

export async function removePush(token: string) {
  await api.delete('/chat/push', authenticated(token))
}

export async function setPushPresence(token: string, visible: boolean) {
  await api.put('/chat/push/presence', { visible }, { ...authenticated(token), timeout: 5000 })
}
