import { expect, test, type Page, type WebSocketRoute } from '@playwright/test'

const api = '/api/v1'
const chat = api + '/chat'
const owner = '11111111-1111-4111-8111-111111111111'
const partner = '22222222-2222-4222-8222-222222222222'
const expires = '2099-12-09T14:35:00Z'
const token = 'fixture-chat-session'
const changed = JSON.stringify({ type: 'chat.changed' })

function message(position: number, text = `Сообщение ${position}`, author_id = partner) {
  return {
    id: `33333333-3333-4333-8333-${String(position).padStart(12, '0')}`,
    author_id,
    position,
    text,
    created_at: '2026-12-09T09:00:00Z',
    edited_at: null as string | null,
    reply_to_id: null,
    reply: null,
    attachments: [],
  }
}

async function setup(page: Page, readPosition = 40, readFailures = 0) {
  let messages = Array.from({ length: 40 }, (_, index) => message(index + 1))
  let frontier = readPosition
  let partnerFrontier = 0
  let loseNextSendResponse = false
  let historyRequests = 0
  const olderRequests: number[] = []
  const readRequests: number[] = []
  const sendIds: string[] = []
  const sockets: WebSocketRoute[] = []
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
      const limit = Number(searchParams.get('limit') ?? 30)
      const before = searchParams.get('before')
      const after = searchParams.get('after')
      const anchor = messages.findIndex((row) => row.id === state().first_unread_id)
      let items
      if (before !== null) {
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
          items,
          older_cursor:
            first !== undefined && messages.some((row) => row.position < first) ? first : null,
          newer_cursor:
            last !== undefined && messages.some((row) => row.position > last) ? last : null,
        },
      })
    }
    if (pathname === chat + '/messages' && method === 'POST') {
      const { id, text } = request.postDataJSON() as { id: string; text: string }
      expect(id).toMatch(/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i)
      sendIds.push(id)
      const existing = messages.find((row) => row.id === id)
      if (existing) return route.fulfill({ status: 200, json: existing })
      const saved = { ...message((messages.at(-1)?.position ?? 0) + 1, text, owner), id }
      messages.push(saved)
      if (loseNextSendResponse) {
        loseNextSendResponse = false
        return route.abort('connectionreset')
      }
      return route.fulfill({ status: 201, json: saved })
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
    readRequests,
    sendIds,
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
    remove: (position: number) => {
      messages = messages.filter((row) => row.position !== position)
    },
    markPartnerRead: (position: number) => {
      partnerFrontier = position
    },
  }
}

test('открывает первое непрочитанное, а не конец истории', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 480 })
  const { row } = await setup(page, 17)
  await expect(row('Сообщение 18')).toBeInViewport()
  await expect(row('Сообщение 30')).not.toBeInViewport()
})

test('без непрочитанных открывает конец, а подгрузка вверх не сдвигает видимую запись', async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 480 })
  const { log, row, olderRequests } = await setup(page)
  await expect(row('Сообщение 40')).toBeInViewport()
  const opening = row('Сообщение 11')
  await opening.scrollIntoViewIfNeeded()
  await log.evaluate((element) => {
    element.scrollTop = 0
  })
  await expect.poll(() => olderRequests.length).toBeGreaterThan(0)
  await expect(row('Сообщение 1')).toBeAttached()
  await expect(opening).toBeInViewport()
})

test('сигнал подгружает новое сообщение без прыжка вниз или отметки непросмотренного', async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 480 })
  const { row, tab, readRequests, sockets, receive } = await setup(page)
  await expect(row('Сообщение 40')).toBeInViewport()
  const anchor = row('Сообщение 20')
  await anchor.scrollIntoViewIfNeeded()
  await expect(anchor).toBeInViewport()
  await expect.poll(() => sockets.length).toBe(1)

  receive(41, 'Новое от второго участника')
  sockets[0].send(changed)

  await expect(row('Новое от второго участника')).toBeAttached()
  await expect(anchor).toBeInViewport()
  await expect(row('Новое от второго участника')).not.toBeInViewport()
  await expect(tab.getByText('1', { exact: true })).toBeVisible()
  expect(readRequests).not.toContain(41)
})

test('прыжок через непросмотренные входящие не продвигает отметку за пропуск', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 480 })
  const { log, row, readRequests } = await setup(page, 17)
  await expect(row('Сообщение 18')).toBeInViewport()
  await expect.poll(() => readRequests.length).toBeGreaterThan(0)
  expect(Math.max(...readRequests)).toBeLessThan(30)

  await log.evaluate((element) =>
    element.scrollTo({ top: element.scrollHeight, behavior: 'instant' }),
  )
  await expect(row('Сообщение 40')).toBeInViewport()
  await expect(row('Сообщение 30')).not.toBeInViewport()
  expect(Math.max(...readRequests)).toBeLessThan(30)
})

test('потерянный ответ не теряет текст, ручной повтор не создаёт дубля', async ({ page }) => {
  const { log, row, sendIds, sockets, loseSendResponse, markPartnerRead } = await setup(page)
  await expect(row('Сообщение 40')).toBeInViewport()
  await expect.poll(() => sockets.length).toBe(1)
  loseSendResponse()
  const text = 'Сообщение с потерянным ответом'
  const input = page.getByRole('textbox', { name: 'Сообщение', exact: true })
  await input.fill(text)
  await page.getByRole('button', { name: 'Отправить', exact: true }).click()
  const retry = page.getByRole('button', { name: 'Повторить отправку', exact: true })
  await expect(retry).toBeVisible()
  await expect
    .poll(async () => (await input.inputValue()) === text || (await row(text).isVisible()))
    .toBe(true)
  expect(sendIds).toHaveLength(1)

  await retry.click()
  await expect(retry).toHaveCount(0)
  await expect(row(text)).toHaveCount(1)
  expect(sendIds).toEqual([sendIds[0], sendIds[0]])

  markPartnerRead(41)
  sockets[0].send(changed)
  await expect(log.getByText('Прочитано', { exact: true })).toBeVisible()
})

test('переподключение сверяет старые строки, удаление и счётчик без отметки новых', async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 480 })
  const { row, tab, sockets, edit, remove, receive, historyRequests, readRequests } =
    await setup(page)
  await expect(row('Сообщение 40')).toBeInViewport()
  await row('Сообщение 20').scrollIntoViewIfNeeded()
  await expect(row('Сообщение 21')).toBeAttached()
  await expect.poll(() => sockets.length).toBe(1)
  const before = historyRequests()
  edit(20, 'Исправлено, пока связь была недоступна')
  remove(21)
  receive(41, 'Отправлено без связи')
  await sockets[0].close({ code: 1013 })
  await expect.poll(() => sockets.length, { timeout: 10_000 }).toBeGreaterThan(1)
  await expect.poll(historyRequests).toBeGreaterThan(before)

  await expect(row('Исправлено, пока связь была недоступна')).toBeInViewport()
  await expect(row('Сообщение 21')).toHaveCount(0)
  await expect(row('Отправлено без связи')).toBeAttached()
  await expect(tab.getByText('1', { exact: true })).toBeVisible()
  expect(readRequests).not.toContain(41)
})

test('черновик и ручной повтор переживают переход в ленту', async ({ page }) => {
  const { tab, row, sendIds, loseSendResponse } = await setup(page)
  const input = page.getByRole('textbox', { name: 'Сообщение', exact: true })
  const feed = page.getByRole('button', { name: 'Лента', exact: true })
  const retry = page.getByRole('button', { name: 'Повторить отправку', exact: true })
  const draft = 'Черновик между экранами'
  await input.fill(draft)
  await input.blur()
  await feed.click()
  await tab.click()
  await expect(input).toHaveValue(draft)

  loseSendResponse()
  await page.getByRole('button', { name: 'Отправить', exact: true }).click()
  await expect(retry).toBeVisible()
  await page.getByRole('button', { name: 'Отправить', exact: true }).blur()
  await feed.click()
  await tab.click()
  await expect(input).toHaveValue(draft)
  await retry.click()
  await expect(retry).toHaveCount(0)
  await expect(row(draft)).toHaveCount(1)
  expect(sendIds).toEqual([sendIds[0], sendIds[0]])
})

test('возврат к прежнему тексту повторяет исходную отправку с тем же ID', async ({ page }) => {
  const { row, sendIds, loseSendResponse } = await setup(page)
  const draft = 'Нельзя сохранить дважды'
  const input = page.getByRole('textbox', { name: 'Сообщение', exact: true })
  const send = page.getByRole('button', { name: 'Отправить', exact: true })
  loseSendResponse()
  await input.fill(draft)
  await send.click()
  await page.getByRole('button', { name: 'Вернуться к тексту', exact: true }).click()
  await expect(input).toHaveValue(draft)
  await send.click()
  await expect.poll(() => sendIds.length).toBe(2)
  expect(sendIds[1]).toBe(sendIds[0])
  await expect(row(draft)).toHaveCount(1)
})

test('после переподключения повторяет неподтверждённое прочтение', async ({ page }) => {
  const { tab, row, sockets, readRequests } = await setup(page, 39, 2)
  await expect(row('Сообщение 40')).toBeInViewport()
  await expect.poll(() => readRequests).toEqual([40, 40])
  await expect(tab.getByText('1', { exact: true })).toBeVisible()
  await expect.poll(() => sockets.length).toBe(1)

  await sockets[0].close({ code: 1013 })
  await expect.poll(() => sockets.length).toBeGreaterThan(1)
  await expect.poll(() => readRequests).toEqual([40, 40, 40])
  await expect(tab.getByText('1', { exact: true })).toHaveCount(0)
})
