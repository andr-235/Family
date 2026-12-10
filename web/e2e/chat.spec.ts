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
    reply_to_id: null as string | null,
    attachments: [],
  }
}

async function setup(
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
      } = request.postDataJSON() as {
        id: string
        text: string
        reply_to_id?: string | null
      }
      expect(id).toMatch(/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i)
      sendIds.push(id)
      const existing = messages.find((row) => row.id === id)
      if (existing) return route.fulfill({ status: 200, json: toResponse(existing) })
      if (reply_to_id && !messages.some((row) => row.id === reply_to_id)) {
        return route.fulfill({ status: 404 })
      }
      const saved = {
        ...message((messages.at(-1)?.position ?? 0) + 1, text, owner),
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
        row.text = request.postDataJSON().text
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

function messageActions(page: Page, text: string, excluding?: string) {
  return page
    .getByRole('log')
    .getByRole('article')
    .filter({ has: page.getByText(text, { exact: true }), hasNotText: excluding })
    .getByRole('button', { name: 'Действия с сообщением', exact: true })
}

test('отвечает на чужое сообщение, не предлагая его изменить или удалить', async ({ page }) => {
  const { log } = await setup(page)
  const original = 'Сообщение 40'
  await expect(log.getByText(original, { exact: true })).toBeVisible()
  await messageActions(page, original).click({ timeout: 3500 })
  await expect(page.getByRole('button', { name: 'Изменить', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Удалить', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Ответить', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Отменить ответ', exact: true })).toBeVisible()
  await page
    .getByRole('textbox', { name: 'Сообщение', exact: true })
    .fill('Ответ второму участнику')
  const sent = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === chat + '/messages' &&
      response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: 'Отправить', exact: true }).click()
  const response = await sent
  expect(response.status()).toBe(201)
  expect(response.request().postDataJSON()).toMatchObject({
    text: 'Ответ второму участнику',
    reply_to_id: message(40).id,
  })
  const reply = log.getByRole('article').filter({ hasText: 'Ответ второму участнику' })
  await expect(reply.getByRole('button', { name: /Сообщение 40/u })).toBeVisible()
})

test('нажатие на цитату подгружает и показывает старый оригинал', async ({ page }) => {
  const replyText = 'Ответ из конца истории'
  const { log, row, olderRequests, aroundRequests } = await setup(page, 40, 0, [
    { ...message(41, replyText, owner), reply_to_id: message(1).id },
  ])
  await expect(row(replyText)).toBeInViewport()
  const original = log.getByRole('article').filter({
    has: page.getByText('Сообщение 1', { exact: true }),
    hasNotText: replyText,
  })
  await expect(original).toHaveCount(0)
  await log
    .getByRole('article')
    .filter({ hasText: replyText })
    .getByRole('button', { name: /Сообщение 1\b/u })
    .click({ timeout: 3500 })
  await expect(original).toBeInViewport()
  expect(aroundRequests).toEqual([message(1).id])
  expect(olderRequests).toEqual([])
})

test('автор меняет давнее сообщение на месте, не теряя отметку «Прочитано»', async ({ page }) => {
  const original = 'Мой старый текст'
  const ownMessage = { ...message(38, original, owner), created_at: '2020-01-01T00:00:00Z' }
  const { log, row, sockets, markPartnerRead } = await setup(page, 40, 0, [ownMessage])
  await expect.poll(() => sockets.length).toBe(1)
  markPartnerRead(38)
  sockets[0].send(changed)
  await expect(log.getByText('Прочитано', { exact: true })).toBeVisible()
  await messageActions(page, original).click({ timeout: 3500 })
  await page.getByRole('button', { name: 'Изменить', exact: true }).click()
  const input = page.getByRole('textbox', { name: 'Сообщение', exact: true })
  await expect(input).toHaveValue(original)
  await input.fill('Мой новый текст')
  const saved = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === chat + '/messages/' + ownMessage.id &&
      response.request().method() === 'PATCH',
  )
  await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
  expect((await saved).status()).toBe(200)
  await expect(row(original)).toHaveCount(0)
  await expect(row('Мой новый текст')).toHaveCount(1)
  const edited = log.getByRole('article').filter({ hasText: 'Мой новый текст' })
  await expect(edited.getByText('Изменено', { exact: true })).toBeVisible()
  await expect(edited.getByText('Прочитано', { exact: true })).toBeVisible()
  const texts = await log.getByRole('article').allTextContents()
  expect(texts.findIndex((text) => text.includes('Мой новый текст'))).toBeLessThan(
    texts.findIndex((text) => text.includes('Сообщение 39')),
  )
})

test('автор отменяет или подтверждает удаление, ответ остаётся вместо оригинала', async ({
  page,
}) => {
  const original = 'Текст, который нужно удалить'
  const ownMessage = { ...message(38, original, owner), created_at: '2020-01-01T00:00:00Z' }
  const replyText = 'Этот ответ остаётся'
  const { log, row } = await setup(page, 40, 0, [
    ownMessage,
    { ...message(40, replyText), reply_to_id: ownMessage.id },
  ])
  await expect(row(replyText)).toBeVisible()
  const beginDelete = async () => {
    await messageActions(page, original, replyText).click({ timeout: 3500 })
    await page.getByRole('button', { name: 'Удалить', exact: true }).click()
  }
  const confirm = page.getByRole('dialog', { name: 'Удалить сообщение?' })
  await beginDelete()
  await confirm.getByRole('button', { name: 'Отмена', exact: true }).click()
  await expect(confirm).toHaveCount(0)
  await expect(log.getByRole('article').filter({ hasText: original })).not.toHaveCount(0)
  await beginDelete()
  const deleted = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === chat + '/messages/' + ownMessage.id &&
      response.request().method() === 'DELETE',
  )
  await confirm.getByRole('button', { name: 'Удалить', exact: true }).click()
  expect((await deleted).status()).toBe(204)
  await expect(row(original)).toHaveCount(0)
  const reply = log.getByRole('article').filter({ hasText: replyText })
  await expect(reply.getByText('Сообщение удалено', { exact: true })).toBeVisible()
  await expect(reply.getByRole('button', { name: 'Сообщение удалено', exact: true })).toHaveCount(0)
  await expect(log.getByText('Сообщение удалено', { exact: true })).toHaveCount(1)
})

test('у собеседника цитата обновляется и исчезает без перезагрузки и нового непрочитанного', async ({
  page,
}) => {
  const original = message(38, 'Исходный текст второго участника')
  const replyText = 'Мой ответ на исходный текст'
  const { log, row, sockets, edit, remove, tab } = await setup(page, 40, 0, [
    original,
    { ...message(41, replyText, owner), reply_to_id: original.id },
  ])
  const reply = log.getByRole('article').filter({ hasText: replyText })
  await expect(row(replyText)).toBeVisible()
  await expect(reply.getByText(original.text, { exact: true })).toBeVisible({ timeout: 3500 })
  await expect.poll(() => sockets.length).toBe(1)
  const updated = 'Исправлено вторым участником'
  edit(38, updated)
  sockets[0].send(changed)
  await expect(row(original.text)).toHaveCount(0)
  await expect(reply.getByText(updated, { exact: true })).toBeVisible()
  await expect(tab).toHaveAccessibleName('Чат')

  remove(38)
  sockets[0].send(changed)
  await expect(row(updated)).toHaveCount(0)
  await expect(reply.getByText('Сообщение удалено', { exact: true })).toBeVisible()
  await expect(log.getByText('Сообщение удалено', { exact: true })).toHaveCount(1)
  await expect(tab).toHaveAccessibleName('Чат')
})

test('долгое нажатие на телефоне открывает действия сообщения', async ({ page }) => {
  const { row } = await setup(page)
  const text = row('Сообщение 40')
  await expect(text).toBeInViewport()
  const touch = { pointerType: 'touch', isPrimary: true, clientX: 35, clientY: 40 }
  await text.dispatchEvent('pointerdown', touch)
  await expect(page.getByRole('button', { name: 'Ответить', exact: true })).toBeVisible()
  await text.dispatchEvent('pointerup', touch)
})

test('черновик обновляет исходную цитату и сохраняет текст при её удалении', async ({ page }) => {
  const { row, sockets, edit, remove } = await setup(page)
  const original = 'Сообщение 40'
  await expect(row(original)).toBeVisible()
  await messageActions(page, original).click()
  await page.getByRole('button', { name: 'Ответить', exact: true }).click()
  const form = page.getByRole('textbox', { name: 'Сообщение', exact: true })
  await form.fill('Сохранить этот ответ')
  await expect.poll(() => sockets.length).toBe(1)
  edit(40, 'Новая цитата в черновике')
  sockets[0].send(changed)
  const composer = page.locator('form.chat-composer')
  await expect(composer.getByText('Новая цитата в черновике', { exact: true })).toBeVisible()
  remove(40)
  sockets[0].send(changed)
  await expect(composer.getByText('Сообщение удалено', { exact: true })).toBeVisible()
  await expect(composer.getByText('Новая цитата в черновике', { exact: true })).toHaveCount(0)
  await expect(form).toHaveValue('Сохранить этот ответ')
  const submit = page.getByRole('button', { name: 'Отправить', exact: true })
  await expect(submit).toBeDisabled()
  await page.getByRole('button', { name: 'Отменить ответ', exact: true }).click()
  await expect(submit).toBeEnabled()
  await submit.click()
  await expect(row('Сохранить этот ответ')).toBeVisible()
})

for (const action of ['Изменить', 'Удалить'] as const) {
  test(`подтверждённое действие «${action}» видно даже когда история недоступна`, async ({
    page,
  }) => {
    const original = 'Моё сообщение перед ошибкой истории'
    const { row, failHistory, sockets } = await setup(page, 40, 0, [message(40, original, owner)])
    await expect(row(original)).toBeVisible()
    await expect.poll(() => sockets.length).toBe(1)
    await messageActions(page, original).click()
    await page.getByRole('button', { name: action, exact: true }).click()
    failHistory()
    if (action === 'Изменить') {
      await page.getByRole('textbox', { name: 'Сообщение', exact: true }).fill('Сохранённая правка')
      await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
      await expect(row('Сохранённая правка')).toBeVisible()
    } else {
      await page
        .getByRole('dialog', { name: 'Удалить сообщение?' })
        .getByRole('button', { name: 'Удалить', exact: true })
        .click()
    }
    await expect(row(original)).toHaveCount(0)
  })
}

test('подтверждённое удаление не ждёт анимацию закрытия', async ({ page }) => {
  await page.addInitScript(() => {
    HTMLDialogElement.prototype.getAnimations = () =>
      [{ finished: new Promise(() => {}) }] as Animation[]
  })
  const original = 'Удалить, не дожидаясь анимации'
  const { row } = await setup(page, 40, 0, [message(40, original, owner)])
  await expect(row(original)).toBeVisible()
  await messageActions(page, original).click()
  await page.getByRole('button', { name: 'Удалить', exact: true }).click()
  await page
    .getByRole('dialog', { name: 'Удалить сообщение?' })
    .getByRole('button', { name: 'Удалить', exact: true })
    .click()
  await expect(row(original)).toHaveCount(0)
})

test('отказ отправки на удалённый оригинал не блокирует правку и не стирает черновик', async ({
  page,
}) => {
  const { row, remove } = await setup(page, 40, 0, [message(39, 'Моё сообщение', owner)])
  const quoteLoaded = page.waitForResponse(
    (response) => new URL(response.url()).searchParams.get('around') === message(40).id,
  )
  await messageActions(page, 'Сообщение 40').click()
  await page.getByRole('button', { name: 'Ответить', exact: true }).click()
  expect((await quoteLoaded).status()).toBe(200)
  const input = page.getByRole('textbox', { name: 'Сообщение', exact: true })
  await input.fill('Не потерять этот текст')
  remove(40)
  await page.getByRole('button', { name: 'Отправить', exact: true }).click()
  await expect(
    page.locator('form.chat-composer').getByText('Сообщение удалено', { exact: true }),
  ).toBeVisible()

  await messageActions(page, 'Моё сообщение').click()
  await page.getByRole('button', { name: 'Изменить', exact: true }).click()
  await input.fill('Правка моего сообщения')
  await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
  await expect(row('Правка моего сообщения')).toBeVisible()
  await expect(input).toHaveValue('Не потерять этот текст')
})
