import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { getPushStatus, registerPush, removePush, setPushPresence } from '../api/chatPush'
import { forgetPushDevice, pushAccount, savePushAccount } from '../storage/chatPushPreference'

function browserSupportsPush() {
  return (
    window.isSecureContext &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  )
}

export function useChatPush(token: string, accountId: string, screen: string) {
  const [key, setKey] = useState<string | null>(null)
  const [enabled, setEnabled] = useState(false)
  const [busy, setBusy] = useState(false)
  const loaded = useRef(false)
  const presence = useRef(Promise.resolve())
  const supported = browserSupportsPush()

  useEffect(() => {
    if (!supported) return
    const saved = pushAccount()
    if (saved && saved !== accountId) {
      void forgetPushDevice().catch(() => undefined)
    }
  }, [accountId, supported])

  useEffect(() => {
    const restore = pushAccount() === accountId
    if (!supported || loaded.current || (!restore && screen !== 'profile')) return
    const request = new AbortController()
    async function initialize() {
      const status = await getPushStatus(token, request.signal)
      if (request.signal.aborted) return
      setKey(status.public_key)
      if (status.public_key && Notification.permission === 'granted' && restore) {
        const registration = await navigator.serviceWorker.getRegistration()
        const subscription = await registration?.pushManager.getSubscription()
        if (!request.signal.aborted && subscription) {
          if (!status.subscribed) await registerPush(token, subscription, request.signal)
          if (!request.signal.aborted) setEnabled(true)
        }
      } else if (status.subscribed && Notification.permission === 'granted') {
        setEnabled(true)
      }
      loaded.current = !request.signal.aborted
    }
    void initialize().catch(() => undefined)
    return () => request.abort()
  }, [accountId, screen, supported, token])

  const chatOpen = screen === 'chat'
  useEffect(() => {
    if (!enabled) return
    let disposed = false
    function update() {
      presence.current = presence.current
        .then(async () => {
          if (disposed) return
          const visible = chatOpen && document.visibilityState === 'visible'
          await setPushPresence(token, visible)
        })
        .catch(() => undefined)
    }
    update()
    document.addEventListener('visibilitychange', update)
    const timer = chatOpen
      ? window.setInterval(() => {
          if (document.visibilityState === 'visible') update()
        }, 10_000)
      : undefined
    return () => {
      disposed = true
      document.removeEventListener('visibilitychange', update)
      window.clearInterval(timer)
    }
  }, [chatOpen, enabled, token])

  async function toggle() {
    if (!key || busy) return
    setBusy(true)
    try {
      if (enabled) {
        await removePush(token)
        setEnabled(false)
        await forgetPushDevice()
        return
      }
      const permission = await Notification.requestPermission()
      if (permission !== 'granted') {
        toast.error('Разреши уведомления в настройках браузера.')
        return
      }
      await navigator.serviceWorker.register('/sw.js')
      const registration = await navigator.serviceWorker.ready
      const subscription =
        (await registration.pushManager.getSubscription()) ??
        (await registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: key,
        }))
      await registerPush(token, subscription)
      savePushAccount(accountId)
      setEnabled(true)
    } catch {
      toast.error('Не удалось изменить настройку уведомлений.')
    } finally {
      setBusy(false)
    }
  }

  return { available: Boolean(key), enabled, busy, toggle }
}
