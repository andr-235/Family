import { expect, type Page, type WebSocketRoute } from '@playwright/test'

import { videoBytes } from './video-fixture'

const api = '/api/v1'
export const chat = api + '/chat'
export const owner = '11111111-1111-4111-8111-111111111111'
const partner = '22222222-2222-4222-8222-222222222222'
const expires = '2099-12-09T14:35:00Z'
const token = 'fixture-chat-session'
const jpeg = Buffer.from(
  '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAEAAQDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAb/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAABgf/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCLAGVxf//Z',
  'base64',
)
export const changed = JSON.stringify({ type: 'chat.changed' })

export const photoFile = (index: number) => ({
  name: `photo-${index}.jpg`,
  mimeType: 'image/jpeg',
  buffer: jpeg,
})

type MediaRef = { type: 'photo' | 'video'; id: string }

export function photo(index: number, position = index) {
  const id = `55555555-5555-4555-8555-${String(index).padStart(12, '0')}`
  return {
    id,
    position,
    type: 'photo' as const,
    content_type: 'image/jpeg',
    size_bytes: jpeg.length,
    duration_ms: null,
    url: api + '/photos/' + id,
  }
}

export function video(index: number, position = index) {
  const id = `66666666-6666-4666-8666-${String(index).padStart(12, '0')}`
  return {
    id,
    position,
    type: 'video' as const,
    content_type: 'video/webm',
    size_bytes: videoBytes.length,
    duration_ms: 1000,
    url: api + '/videos/' + id,
  }
}

export function message(
  position: number,
  text: string | null = `Сообщение ${position}`,
  author_id = partner,
  attachments: (ReturnType<typeof photo> | ReturnType<typeof video>)[] = [],
) {
  return {
    id: `33333333-3333-4333-8333-${String(position).padStart(12, '0')}`,
    author_id,
    position,
    text,
    created_at: '2026-12-09T09:00:00Z',
    edited_at: null as string | null,
    reply_to_id: null as string | null,
    attachments,
  }
}

export async function setup(
  page: Page,
  readPosition = 40,
  readFailures = 0,
  overrides: ReturnType<typeof message>[] = [],
) {
  let messages = Array.from({ length: 40 }, (_, index) => message(index + 1))
    .filter(({ position }) => !overrides.some((row) => row.position === position))
    .concat(overrides)
    .sort((a, b) => a.position - b.position)
  const deletedAuthors = new Map<string, string>()
  let frontier = readPosition
  let partnerFrontier = 0
  let loseNextSendResponse = false
  let historyRequests = 0
  let historyUnavailable = false
  const aroundRequests: string[] = []
  const olderRequests: number[] = []
  const readRequests: number[] = []
  const sendIds: string[] = []
  const sockets: WebSocketRoute[] = []
  const uploads: string[] = []
  const videoReads: string[] = []
  const uploadPlans = new Map<string, (() => Promise<number>)[]>()
  const sentAttachments: MediaRef[][] = []
  const savedAttachments: MediaRef[][] = []
  let failNextEdit = false

  const media = (refs: MediaRef[]) =>
    refs.map(({ id, type }, index) => {
      const row = (type === 'photo' ? photo : video)(Number(id.slice(-12)), index + 1)
      expect(row.id).toBe(id)
      return row
    })
  const remove = (position: number) => {
    const target = messages.find((row) => row.position === position)
    if (!target) return
    deletedAuthors.set(target.id, target.author_id)
    messages = messages.filter((row) => row.position !== position)
  }
  const toResponse = (row: ReturnType<typeof message>) => {
    const id = row.reply_to_id
    const target = messages.find((item) => item.id === id)
    const author = id ? deletedAuthors.get(id) : undefined
    const reply = target
      ? { id: target.id, author_id: target.author_id, text: target.text, deleted: false }
      : author
        ? { id, author_id: author, text: null, deleted: true }
        : null
    return { ...row, reply }
  }
  const signalChange = () => sockets.forEach((socket) => socket.send(changed))
  const state = () => {
    const unread = messages.filter((row) => row.author_id === partner && row.position > frontier)
    return {
      unread_count: unread.length,
      first_unread_id: unread[0]?.id ?? null,
      own_read_position: frontier,
      partner_read_position: partnerFrontier,
    }
  }

  await page.routeWebSocket(/\/api\/v1\/chat\/ws(?:\?.*)?$/, (socket) => {
    expect(new URL(socket.url()).search).toBe('')
    socket.onMessage((frame) => {
      expect(JSON.parse(frame.toString())).toEqual({ type: 'auth', token })
      sockets.push(socket)
      socket.send(changed)
    })
  })

  await page.route('**/api/**', async (route) => {
    const request = route.request()
    const { pathname, searchParams } = new URL(request.url())
    const method = request.method()
    switch (pathname) {
      case api + '/auth/login':
        return route.fulfill({
          json: { access_token: token, token_type: 'bearer', expires_at: expires },
        })
      case api + '/me':
        return route.fulfill({
          json: { id: owner, login: 'owner', role: 'owner', created_at: expires },
        })
      case api + '/profiles':
        return route.fulfill({
          json: [
            { id: owner, display_name: 'Андрей', avatar_revision: null },
            { id: partner, display_name: 'Участник семьи', avatar_revision: null },
          ],
        })
      case api + '/posts':
        return route.fulfill({ json: { items: [], limit: 20, next_cursor: null } })
    }

    expect(request.headers().authorization).toBe(`Bearer ${token}`)
    if (pathname === api + '/photos' && method === 'POST') {
      expect(request.headers()['content-type']).toMatch(/^multipart\/form-data/)
      const file = request.postData()?.match(/name="file"; filename="(photo-(\d+)\.jpg)"/)
      if (!file) return route.fulfill({ status: 422 })
      const [, name, index] = file
      uploads.push(name)
      const plan = uploadPlans.get(name)?.shift()
      const status = plan ? await plan() : 201
      if (status !== 201) return route.fulfill({ status, json: { detail: 'Temporary' } })
      return route.fulfill({
        status,
        json: { photo_id: photo(Number(index)).id, expires_at: expires },
      })
    }
    if (pathname.startsWith(api + '/photos/') && method === 'GET') {
      return route.fulfill({ contentType: 'image/jpeg', body: jpeg })
    }
    if (pathname === api + '/videos' && method === 'POST') {
      const file = request.postData()?.match(/name="file"; filename="(video-(\d+)\.webm)"/)
      if (!file) return route.fulfill({ status: 422 })
      const [, name, index] = file
      uploads.push(name)
      const plan = uploadPlans.get(name)?.shift()
      const status = plan ? await plan() : 201
      if (status !== 201) return route.fulfill({ status })
      return route.fulfill({
        status,
        json: { video_id: video(Number(index)).id, expires_at: expires },
      })
    }
    if (pathname.startsWith(api + '/videos/') && method === 'GET') {
      videoReads.push(pathname.split('/').at(-1) ?? '')
      return route.fulfill({ contentType: 'video/webm', body: videoBytes })
    }
    if (pathname === chat && method === 'GET') return route.fulfill({ json: state() })
    if (pathname === chat + '/read' && method === 'PUT') {
      const row = messages.find(({ id }) => id === request.postDataJSON().through_message_id)
      if (!row || row.author_id !== partner) return route.fulfill({ status: 404 })
      readRequests.push(row.position)
      if (readFailures > 0) {
        readFailures -= 1
        return route.fulfill({ status: 503 })
      }
      frontier = Math.max(frontier, row.position)
      return route.fulfill({ json: state() })
    }
    if (pathname === chat + '/messages' && method === 'GET') {
      historyRequests += 1
      if (historyUnavailable) return route.fulfill({ status: 503 })
      const limit = Number(searchParams.get('limit') ?? 30)
      const before = searchParams.get('before')
      const after = searchParams.get('after')
      const anchor = messages.findIndex((row) => row.id === state().first_unread_id)
      const around = searchParams.get('around')
      let items
      if (around !== null) {
        aroundRequests.push(around)
        const target = messages.findIndex((row) => row.id === around)
        if (target < 0) return route.fulfill({ status: 404 })
        const start = Math.max(0, target - Math.floor(limit / 2))
        items = messages.slice(start, start + limit)
      } else if (before !== null) {
        olderRequests.push(Number(before))
        items = messages.filter((row) => row.position < Number(before)).slice(-limit)
      } else if (after !== null) {
        items = messages.filter((row) => row.position > Number(after)).slice(0, limit)
      } else {
        const start =
          anchor < 0
            ? Math.max(0, messages.length - limit)
            : Math.max(0, anchor - Math.floor(limit / 2))
        items = messages.slice(start, start + limit)
      }
      const first = items[0]?.position
      const last = items.at(-1)?.position
      return route.fulfill({
        json: {
          items: items.map(toResponse),
          older_cursor:
            first !== undefined && messages.some((row) => row.position < first) ? first : null,
          newer_cursor:
            last !== undefined && messages.some((row) => row.position > last) ? last : null,
        },
      })
    }
    if (pathname === chat + '/messages' && method === 'POST') {
      const {
        id,
        text,
        reply_to_id = null,
        attachments = [],
      } = request.postDataJSON() as {
        id: string
        text?: string | null
        reply_to_id?: string | null
        attachments?: MediaRef[]
      }
      expect(id).toMatch(/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i)
      sendIds.push(id)
      sentAttachments.push(attachments)
      const existing = messages.find((row) => row.id === id)
      if (existing) return route.fulfill({ status: 200, json: toResponse(existing) })
      if (reply_to_id && !messages.some((row) => row.id === reply_to_id)) {
        return route.fulfill({ status: 404 })
      }
      const saved = {
        ...message((messages.at(-1)?.position ?? 0) + 1, text ?? null, owner, media(attachments)),
        id,
        reply_to_id,
      }
      messages.push(saved)
      if (loseNextSendResponse) {
        loseNextSendResponse = false
        return route.abort('connectionreset')
      }
      return route.fulfill({ status: 201, json: toResponse(saved) })
    }
    const messagePath = chat + '/messages/'
    if (pathname.startsWith(messagePath) && (method === 'PATCH' || method === 'DELETE')) {
      const row = messages.find(({ id }) => id === pathname.slice(messagePath.length))
      if (!row) return route.fulfill({ status: 404 })
      if (row.author_id !== owner) return route.fulfill({ status: 403 })
      if (method === 'DELETE') {
        remove(row.position)
        await route.fulfill({ status: 204 })
      } else {
        const update = request.postDataJSON() as { text?: string | null; attachments?: MediaRef[] }
        savedAttachments.push(update.attachments ?? [])
        if (failNextEdit) {
          failNextEdit = false
          return route.fulfill({ status: 503, json: { detail: 'Temporary' } })
        }
        if (update.text !== undefined) row.text = update.text
        if (update.attachments) row.attachments = media(update.attachments)
        row.edited_at = expires
        await route.fulfill({ json: toResponse(row) })
      }
      signalChange()
      return
    }
    return route.fulfill({ status: 404, json: { detail: 'Unexpected test request' } })
  })

  await page.goto('/')
  await page.getByLabel('Логин', { exact: true }).fill('owner')
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  const nav = page.getByRole('navigation', { name: 'Основная навигация' })
  await expect(nav.getByRole('button', { name: 'Лента', exact: true })).toBeVisible()

  const tab = nav.getByRole('button', { name: /^Чат(?:\s|$)/u })
  await expect(tab, 'в нижней навигации доступен экран чата').toBeVisible({ timeout: 3500 })
  await tab.click()
  const log = page.getByRole('log', { name: 'История сообщений' })
  const row = (text: string) => log.getByText(text, { exact: true })
  return {
    tab,
    log,
    row,
    olderRequests,
    aroundRequests,
    failHistory: () => {
      historyUnavailable = true
    },
    readRequests,
    sendIds,
    sentAttachments,
    savedAttachments,
    uploads,
    videoReads,
    planUpload: (name: string, ...plans: (() => Promise<number>)[]) => uploadPlans.set(name, plans),
    failEdit: () => {
      failNextEdit = true
    },
    sockets,
    historyRequests: () => historyRequests,
    loseSendResponse: () => {
      loseNextSendResponse = true
    },
    receive: (position: number, text: string) => messages.push(message(position, text)),
    edit: (position: number, text: string) => {
      messages = messages.map((row) =>
        row.position === position ? { ...row, text, edited_at: expires } : row,
      )
    },
    remove,
    markPartnerRead: (position: number) => {
      partnerFrontier = position
    },
  }
}
