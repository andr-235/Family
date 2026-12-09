import { expect, test, type Page } from '@playwright/test'

const accountId = '11111111-1111-4111-8111-111111111111'
const expires = '2099-12-09T14:35:00Z'

function post(number: number, text: string) {
  return {
    id: `33333333-3333-4333-8333-${String(number).padStart(12, '0')}`,
    author_id: accountId,
    created_at: `2026-12-${String(number).padStart(2, '0')}T10:00:00Z`,
    event_date: null,
    text,
    attachments: [],
    pinned: false,
    like: null,
    unread_comment_id: null as string | null,
    is_favorite: false,
    is_new: false,
  }
}

async function setup(
  page: Page,
  captions = false,
  foreignPost = false,
  unread = false,
  unreadComment: string | null = null,
) {
  const first = post(8, 'Первый пост')
  if (foreignPost) first.author_id = '22222222-2222-4222-8222-222222222222'
  first.is_new = unread
  first.unread_comment_id = unreadComment
  const second = post(7, 'Старый пост')
  const fresh = post(9, 'Новый пост')
  let current = captions
    ? [
        {
          ...first,
          event_date: '2025-08-13',
          text: 'Утром поехали за город. '.repeat(15) + 'Конец длинной подписи.',
        },
        { ...second, text: 'Короткая подпись' },
      ]
    : [first]
  let oldestFailed = true
  let hold: () => void = () => {}
  const initial = new Promise<void>((resolve) => {
    hold = resolve
  })
  const requests: (string | null)[] = []
  const likeActions: string[] = []
  const favoriteActions: boolean[] = []
  const seenActions: string[] = []
  const memoriesRequests: { day: string; offset: string | null }[] = []
  await page.setViewportSize({ width: 320, height: 720 })
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url())
    const method = route.request().method()
    switch (url.pathname) {
      case '/api/v1/auth/login':
        return route.fulfill({
          json: { access_token: 'fixture-only', token_type: 'bearer', expires_at: expires },
        })
      case '/api/v1/me':
        return route.fulfill({
          json: { id: accountId, login: 'owner', role: 'owner', created_at: expires },
        })
      case '/api/v1/profiles':
        return route.fulfill({ json: [] })
      case '/api/v1/me/posts-seen':
        expect(method).toBe('PUT')
        expect(route.request().postDataJSON()).toEqual({ through_post_id: first.id })
        seenActions.push(first.id)
        first.is_new = false
        return route.fulfill({ status: 204 })
      case '/api/v1/posts': {
        const day = url.searchParams.get('day')
        if (day !== null) {
          expect(day).toMatch(/^\d{4}-\d{2}-\d{2}$/)
          expect(url.searchParams.has('cursor')).toBe(false)
          expect(url.searchParams.has('pagination')).toBe(false)
          const offset = url.searchParams.get('offset')
          memoriesRequests.push({ day, offset })
          const memory = {
            ...second,
            text: offset ? 'Более раннее воспоминание' : 'Запись за этот день',
          }
          return route.fulfill({
            json: { items: [memory], limit: 20, next_offset: offset ? null : 37 },
          })
        }
        expect(url.searchParams.get('pagination')).toBe('cursor')
        expect(url.searchParams.has('offset')).toBe(false)
        expect(url.searchParams.has('limit')).toBe(false)
        const cursor = url.searchParams.get('cursor')
        requests.push(cursor)
        if (cursor === 'older') {
          if (oldestFailed) {
            oldestFailed = false
            return route.fulfill({ status: 503, json: { detail: 'Temporary' } })
          }
          return route.fulfill({ json: { items: [second], limit: 20, next_cursor: null } })
        }
        await initial
        return route.fulfill({
          json: { items: current, limit: 20, next_cursor: current.length ? 'older' : null },
        })
      }
      case `/api/v1/me/favorites/${first.id}`: {
        expect(method).toBe('PUT')
        const { saved } = route.request().postDataJSON()
        expect(typeof saved).toBe('boolean')
        favoriteActions.push(saved)
        first.is_favorite = saved
        return route.fulfill({ status: 204 })
      }
      case `/api/v1/likes/posts/${first.id}`:
        likeActions.push(method === 'PUT' ? route.request().postDataJSON().type : method)
        return route.fulfill({ status: 204 })
      case `/api/v1/posts/${first.id}`:
        if (method === 'DELETE') {
          current = []
          return route.fulfill({ status: 204 })
        }
        break
    }
    return route.fulfill({ status: 404, json: { detail: 'Fixture route unavailable' } })
  })
  await page.goto('/')
  await page.getByLabel('Логин', { exact: true }).fill('owner')
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  return {
    hold,
    requests,
    likeActions,
    favoriteActions,
    memoriesRequests,
    seenActions,
    publish: () => {
      current = [fresh, ...current]
    },
  }
}

test('new posts wait behind a button and older pages retry without hiding existing posts', async ({
  page,
}) => {
  const { hold, requests, publish } = await setup(page)
  await expect(page.getByRole('status', { name: 'Загружаем записи…' })).toBeVisible()
  hold()
  await expect(page.getByText('Первый пост')).toBeVisible()
  await page.getByRole('button', { name: 'Ещё записи' }).click()
  await expect(page.getByText('Не удалось загрузить следующие записи.')).toBeVisible()
  await expect(page.getByText('Первый пост')).toBeVisible()
  await page.getByRole('button', { name: 'Повторить' }).click()
  await expect(page.getByText('Старый пост')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Ещё записи' })).toHaveCount(0)
  expect(requests.slice(0, 3)).toEqual([null, 'older', 'older'])

  publish()
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  const update = page.getByRole('button', { name: 'Новые записи' })
  await expect(update).toBeVisible()
  await expect(page.getByText('Новый пост', { exact: true })).toHaveCount(0)
  await expect(page.getByText('Старый пост')).toBeVisible()
  await update.click()
  await expect(page.getByText('Новый пост', { exact: true })).toBeVisible()
  await expect(update).toHaveCount(0)
})

test('confirmed deletion removes the post without offering undo', async ({ page }) => {
  const { hold } = await setup(page)
  hold()
  const caption = page.getByText('Первый пост')
  await expect(caption).toBeVisible()
  await page.getByLabel('Действия с записью').click()
  await page.getByRole('button', { name: 'Удалить', exact: true }).click()
  await page
    .getByRole('dialog', { name: 'Удалить запись?' })
    .getByRole('button', { name: 'Удалить запись' })
    .click()
  await expect(caption).toHaveCount(0)
  await expect(page.getByText('Запись удалена.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Отменить', exact: true })).toHaveCount(0)
})

test('short captions stay visible and long captions disclose their full text', async ({ page }) => {
  const { hold } = await setup(page, true)
  hold()
  await expect(page.getByText('Короткая подпись')).toBeVisible()
  await expect(page.getByText('Дата события:')).toBeVisible()
  const toggle = page.getByRole('button', { name: 'Читать дальше' })
  const end = page.getByText('Конец длинной подписи.', { exact: false })
  await expect(toggle).toHaveCount(1)
  await expect(end).toHaveCount(0)
  await toggle.click()
  await expect(end).toBeVisible()
  const expanded = page.getByRole('button', { name: 'Свернуть подпись' })
  await expect(expanded).toHaveAttribute('aria-expanded', 'true')
  await expanded.click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(end).toHaveCount(0)
})

test('feed sets, changes and removes the type of like through the likes API', async ({ page }) => {
  const { hold, likeActions } = await setup(page, false, true)
  hold()
  const button = page.getByRole('button', { name: 'Нравится', exact: true })
  await expect(button).toHaveAttribute('aria-pressed', 'false')
  await button.click()
  await expect(button).toHaveAttribute('aria-pressed', 'true')
  const picker = page.getByLabel('Выбрать тип лайка')
  await picker.click()
  await page
    .getByRole('group', { name: 'Тип лайка' })
    .getByRole('button', { name: 'Смешно' })
    .click()
  await expect(picker).toBeFocused()
  const laugh = page.getByRole('button', { name: 'Смешно', exact: true })
  await expect(laugh).toHaveAttribute('aria-pressed', 'true')
  await laugh.click()
  await expect(button).toHaveAttribute('aria-pressed', 'false')
  expect(likeActions).toEqual(['like', 'laugh', 'DELETE'])
})

test('feed reads and manages comments through the standalone API', async ({ page }) => {
  const { hold } = await setup(page)
  const postId = post(8, '').id
  const path = '/api/v1/comments'
  const other = {
    id: '22222222-2222-4222-8222-222222222222',
    author_id: '44444444-4444-4444-8444-444444444444',
    text: 'Чужой комментарий',
    created_at: expires,
    reply_to_id: null,
  }
  const own = {
    ...other,
    id: '55555555-5555-4555-8555-555555555555',
    author_id: accountId,
    text: 'Мой комментарий',
  }
  const calls: string[] = []
  await page.route('**/api/v1/comments**', (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const method = req.method()
    expect(req.headers().authorization).toBe('Bearer fixture-only')
    calls.push(method)
    if (method === 'GET') {
      expect(url.pathname).toBe(path)
      expect(url.searchParams.get('post_id')).toBe(postId)
      return route.fulfill({ json: { items: [other], next_offset: null } })
    }
    if (method === 'PUT') {
      expect(url.pathname).toBe(`${path}/${other.id}/read`)
      return route.fulfill({ status: 204 })
    }
    if (method === 'POST') {
      expect(url.pathname).toBe(path)
      expect(req.postDataJSON()).toEqual({ post_id: postId, text: own.text, reply_to_id: null })
      return route.fulfill({ status: 201, json: own })
    }
    expect(url.pathname).toBe(`${path}/${own.id}`)
    if (method === 'PATCH') {
      expect(req.postDataJSON()).toEqual({ text: 'Исправлено' })
      return route.fulfill({ json: { ...own, text: 'Исправлено' } })
    }
    expect(method).toBe('DELETE')
    return route.fulfill({ status: 204 })
  })

  hold()
  await page.getByRole('button', { name: 'Комментарии', exact: true }).click()
  await expect(page.getByText(other.text)).toBeVisible()
  await expect.poll(() => calls).toEqual(['GET', 'PUT'])
  await page.getByLabel('Текст комментария', { exact: true }).fill(own.text)
  await page.getByRole('button', { name: 'Отправить комментарий' }).click()
  await expect(page.getByText(own.text)).toBeVisible()
  await page.getByRole('button', { name: 'Изменить свой комментарий' }).click()
  await page.getByLabel('Редактировать текст комментария').fill('Исправлено')
  await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
  await expect(page.getByText('Исправлено')).toBeVisible()
  await page.getByRole('button', { name: 'Удалить свой комментарий' }).click()
  await expect(page.getByText('Исправлено')).toHaveCount(0)
  expect(calls).toEqual(['GET', 'PUT', 'POST', 'PATCH', 'DELETE'])
})

test('comments use the server offset, keep earlier items on retry, and mark only displayed pages read', async ({
  page,
}) => {
  const first = {
    id: '22222222-2222-4222-8222-222222222222',
    author_id: '44444444-4444-4444-8444-444444444444',
    text: 'Первый комментарий',
    created_at: expires,
    reply_to_id: null,
  }
  const last = {
    ...first,
    id: '55555555-5555-4555-8555-555555555555',
    text: 'Поздний комментарий',
    reply_to_id: first.id,
  }
  const { hold } = await setup(page, false, false, false, last.id)
  const offsets: Array<string | null> = []
  const read: string[] = []
  let fail = true
  await page.route('**/api/v1/comments**', (route) => {
    const url = new URL(route.request().url())
    if (route.request().method() === 'PUT') {
      read.push(url.pathname)
      return route.fulfill({ status: 204 })
    }
    const offset = url.searchParams.get('offset')
    offsets.push(offset)
    if (offset === '0') return route.fulfill({ json: { items: [first], next_offset: 37 } })
    if (fail) {
      fail = false
      return route.fulfill({ status: 503 })
    }
    return route.fulfill({ json: { items: [last], next_offset: null } })
  })

  hold()
  await page.getByRole('button', { name: /Комментарии/ }).click()
  const more = page.getByRole('button', { name: 'Загрузить ещё комментарии' })
  const unread = page.getByRole('img', { name: 'Есть новые комментарии' })
  await expect(page.getByText(first.text, { exact: true })).toBeVisible()
  await expect.poll(() => read).toEqual([`/api/v1/comments/${first.id}/read`])
  await expect(unread).toBeVisible()
  await more.click()
  await expect(page.getByRole('alert')).toHaveText('Не удалось загрузить следующие комментарии.')
  await expect(page.getByText(first.text, { exact: true })).toBeVisible()
  await more.click()
  await expect(page.getByText(last.text, { exact: true })).toBeVisible()
  await expect(more).toHaveCount(0)
  await expect(unread).toHaveCount(0)
  expect(offsets).toEqual(['0', '37', '37'])
  expect(read).toEqual([`/api/v1/comments/${first.id}/read`, `/api/v1/comments/${last.id}/read`])
})

test('feed changes a private favorite through one PUT endpoint', async ({ page }) => {
  const { hold, favoriteActions } = await setup(page)
  const statusLookups: string[] = []
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/v1/me/favorites/state')
      statusLookups.push(request.url())
  })
  hold()
  for (const name of ['В избранное', 'Убрать из избранного']) {
    await page.getByLabel('Действия с записью').click()
    await page.getByRole('button', { name, exact: true }).click()
  }
  await expect.poll(() => favoriteActions).toEqual([true, false])
  expect(statusLookups).toEqual([])
})

test('memories load through the posts date filter and use the server offset', async ({ page }) => {
  const { hold, memoriesRequests } = await setup(page)
  hold()
  await page.getByRole('button', { name: 'Профиль', exact: true }).click()
  await page.getByRole('button', { name: 'В этот день', exact: true }).click()
  await expect(page.getByText('Запись за этот день', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Смотреть более ранние записи' }).click()
  await expect(page.getByText('Более раннее воспоминание', { exact: true })).toBeVisible()
  expect(memoriesRequests.map(({ offset }) => offset)).toEqual([null, '37'])
  expect(memoriesRequests[1].day).toBe(memoriesRequests[0].day)
})

test('new entries remain marked until the reader explicitly marks them seen', async ({ page }) => {
  const { hold, seenActions } = await setup(page, false, true, true)
  hold()
  const label = page.getByRole('article').getByText('Новая запись', { exact: true })
  await expect(label).toBeVisible()
  expect(seenActions).toHaveLength(0)
  await page.getByRole('button', { name: 'Отметить записи просмотренными' }).click()
  await expect(label).toHaveCount(0)
  expect(seenActions).toHaveLength(1)
})

test('favorites retry and return to the profile through the shared collection', async ({
  page,
}) => {
  const { hold, favoriteActions } = await setup(page)
  let attempts = 0
  await page.route(/\/api\/v1\/me\/favorites(?:\?.*)?$/, async (route) => {
    attempts += 1
    if (attempts === 1) return route.fulfill({ status: 503, json: { detail: 'Temporary' } })
    const saved = { ...post(8, 'Сохранённая запись'), is_favorite: true }
    return route.fulfill({
      json: { items: favoriteActions.length ? [] : [saved], next_offset: null },
    })
  })
  hold()
  await page.getByRole('button', { name: 'Профиль', exact: true }).click()
  await page.getByRole('button', { name: 'Избранное', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('Не удалось загрузить избранное.')
  await page.getByRole('button', { name: 'Повторить' }).click()
  await expect(page.getByText('Сохранённая запись', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Убрать из избранного' }).click()
  await expect(page.getByText('Пока нет избранных записей.')).toBeVisible()
  expect(favoriteActions).toEqual([false])
  await page.getByRole('button', { name: 'Назад в профиль' }).click()
  await expect(page.getByRole('button', { name: 'Избранное', exact: true })).toBeVisible()
})

test('the like picker remains open while tabbing through choices and closes on leaving', async ({
  page,
}) => {
  const { hold } = await setup(page, false, true)
  hold()
  const picker = page.getByLabel('Выбрать тип лайка')
  const options = page.getByRole('group', { name: 'Тип лайка' })
  await picker.press('Enter')
  await expect(options).toBeVisible()
  for (const name of ['Нравится', 'Смешно', 'Удивительно', 'Грустно']) {
    await page.keyboard.press('Tab')
    await expect(options.getByRole('button', { name, exact: true })).toBeFocused()
  }
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Комментарии', exact: true })).toBeFocused()
  await expect(options).toBeHidden()
})
