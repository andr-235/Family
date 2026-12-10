import { readFile } from 'node:fs/promises'
import { runInNewContext } from 'node:vm'
import { expect, test } from '@playwright/test'
import { setup } from './chat-fixture'

test('push displays one generic notification and opens the chat without trusting payload', async () => {
  const handlers = new Map<string, (event: unknown) => void>()
  const notifications: [string, { tag: string; body?: string }][] = []
  const opened: string[] = []
  let pending: Promise<unknown> | undefined
  let closed = false
  const self = {
    addEventListener: (name: string, handler: (event: unknown) => void) =>
      handlers.set(name, handler),
    registration: {
      showNotification: async (title: string, options: { tag: string; body?: string }) => {
        notifications.push([title, options])
      },
    },
    clients: { matchAll: async () => [], openWindow: async (url: string) => opened.push(url) },
    location: { origin: 'https://family.example' },
  }
  runInNewContext(await readFile('public/sw.js', 'utf8'), { self, URL })
  const waitUntil = (task: Promise<unknown>) => {
    pending = task
  }
  for (const secret of ['Частное сообщение 1', 'Частное сообщение 2']) {
    handlers.get('push')?.({ data: { text: () => secret }, waitUntil })
    await pending
  }
  expect(notifications).toHaveLength(2)
  expect(notifications[0][0]).toBe('Новое сообщение в Family')
  expect(notifications[0][1].body).toBeUndefined()
  expect(notifications[0][1].tag).toBe('family-chat')
  expect(notifications[1]).toEqual(notifications[0])
  handlers.get('notificationclick')?.({
    notification: {
      tag: 'family-chat',
      data: { url: 'https://other.example' },
      close: () => {
        closed = true
      },
    },
    waitUntil,
  })
  await pending
  expect(closed).toBe(true)
  expect(opened).toEqual(['https://family.example/chat'])
})

test('push is opt-in and reports presence only after the device subscribes', async ({ page }) => {
  await page.addInitScript(() => {
    const endpoint = 'https://fcm.googleapis.com/fcm/send/browser-fixture'
    let subscription: {
      toJSON: () => { endpoint: string; keys: { p256dh: string; auth: string } }
      unsubscribe: () => Promise<boolean>
    } | null = null
    const registration = {
      pushManager: {
        getSubscription: async () => subscription,
        subscribe: async () => {
          subscription = {
            toJSON: () => ({ endpoint, keys: { p256dh: 'public-fixture', auth: 'auth-fixture' } }),
            unsubscribe: async () => {
              subscription = null
              return true
            },
          }
          return subscription
        },
      },
    }
    const worker = Object.assign(new EventTarget(), {
      getRegistration: async () => registration,
      register: async () => registration,
      ready: Promise.resolve(registration),
    })
    Object.defineProperty(navigator, 'serviceWorker', { value: worker })
    Object.defineProperty(Notification, 'requestPermission', { value: async () => 'granted' })
  })
  await setup(page)
  const transport: { method: string; visible?: boolean }[] = []
  let subscribed = false
  await page.route('**/api/v1/chat/push**', async (route) => {
    const request = route.request()
    const method = request.method()
    expect(request.headers().authorization).toMatch(/^Bearer /)
    if (method === 'GET') return route.fulfill({ json: { public_key: 'fake-key', subscribed } })
    if (request.url().endsWith('/presence')) {
      transport.push({ method, visible: request.postDataJSON().visible })
    } else {
      subscribed = method === 'PUT'
      transport.push({ method })
    }
    return route.fulfill({ status: 204 })
  })
  await page.getByRole('button', { name: 'Профиль', exact: true }).click()
  const enable = page.getByRole('button', { name: /Включить уведомления чата/ })
  await expect(enable).toBeVisible()
  expect(transport).toEqual([])
  await enable.click()
  await expect.poll(() => transport).toContainEqual({ method: 'PUT', visible: false })
  await page.getByRole('button', { name: /^Чат(?:\s|$)/ }).click()
  await expect.poll(() => transport.at(-1)).toEqual({ method: 'PUT', visible: true })
  await page.getByRole('button', { name: 'Лента', exact: true }).click()
  await expect.poll(() => transport.at(-1)).toEqual({ method: 'PUT', visible: false })
  await page.evaluate(() =>
    navigator.serviceWorker.dispatchEvent(
      new MessageEvent('message', { data: { type: 'family.open-chat' } }),
    ),
  )
  await expect(page.getByRole('log', { name: 'История сообщений' })).toBeVisible()
  await page.getByRole('button', { name: 'Профиль', exact: true }).click()
  await page.getByRole('button', { name: /Выключить уведомления чата/ }).click()
  await expect(enable).toBeVisible()
  expect(transport).toContainEqual({ method: 'DELETE' })
})
