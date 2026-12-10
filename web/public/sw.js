const chatTag = 'family-chat'
const chatURL = new URL('/chat', self.location.origin).href

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim())
})

self.addEventListener('push', (event) => {
  event.waitUntil(
    self.registration.showNotification('Новое сообщение в Family', {
      tag: chatTag,
      icon: '/family-icon-192.png',
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  if (event.notification.tag !== chatTag) return
  event.notification.close()
  event.waitUntil(openChat())
})

async function openChat() {
  const tabs = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
  const tab = tabs.find((client) => {
    const url = new URL(client.url)
    return url.origin === self.location.origin && !/^[/]invite[/]?$/.test(url.pathname)
  })
  if (!tab) return self.clients.openWindow(chatURL)
  tab.postMessage({ type: 'family.open-chat' })
  return tab.focus()
}
