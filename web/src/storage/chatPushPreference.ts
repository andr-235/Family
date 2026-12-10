const key = 'family:chat-push-account'

export function pushAccount() {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

export function savePushAccount(accountId: string | null) {
  try {
    if (accountId === null) localStorage.removeItem(key)
    else localStorage.setItem(key, accountId)
  } catch {
    // The active browser session can still use push without a saved preference.
  }
}

export async function forgetPushDevice() {
  savePushAccount(null)
  const registration = await navigator.serviceWorker?.getRegistration()
  const subscription = await registration?.pushManager.getSubscription()
  await subscription?.unsubscribe()
}
