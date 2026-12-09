import { expect, test, type Page } from '@playwright/test'

const accountId = '11111111-1111-4111-8111-111111111111'
const expires = '2099-12-09T14:35:00Z'

function post(number: number, text: string) {
  return {
    id: `33333333-3333-4333-8333-${String(number).padStart(12, '0')}`,
    author_id: accountId, created_at: `2026-12-${String(number).padStart(2, '0')}T10:00:00Z`,
    event_date: null, text, photos: [], pinned: false, hearted: false, unread_comment_id: null,
  }
}

async function setup(page: Page, captions = false) {
  const first = post(8, 'Первый пост')
  const second = post(7, 'Старый пост')
  const fresh = post(9, 'Новый пост')
  let current = captions ? [
    { ...first, event_date: '2025-08-13', text: 'Утром поехали за город. '.repeat(15) + 'Конец длинной подписи.' },
    { ...second, text: 'Короткая подпись' },
  ] : [first]
  let oldestFailed = true
  let hold: () => void = () => {}
  const initial = new Promise<void>((resolve) => { hold = resolve })
  const requests: (string | null)[] = []
  await page.setViewportSize({ width: 320, height: 720 })
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url())
    const method = route.request().method()
    switch (url.pathname) {
      case '/api/v1/auth/login':
        return route.fulfill({ json: { access_token: 'fixture-only', token_type: 'bearer', expires_at: expires } })
      case '/api/v1/me':
        return route.fulfill({ json: { id: accountId, login: 'owner', role: 'owner', created_at: expires } })
      case '/api/v1/profiles':
      case '/api/v1/me/favorites/state':
        return route.fulfill({ json: [] })
      case '/api/v1/posts': {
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
        return route.fulfill({ json: { items: current, limit: 20, next_cursor: current.length ? 'older' : null } })
      }
      case `/api/v1/posts/${first.id}`:
        if (method === 'DELETE') {
          current = []
          return route.fulfill({ status: 204 })
        }
        break
      case `/api/v1/posts/${first.id}/restore`:
        expect(method).toBe('POST')
        current = [first]
        return route.fulfill({ json: first })
    }
    return route.fulfill({ status: 404, json: { detail: 'Fixture route unavailable' } })
  })
  await page.goto('/')
  await page.getByLabel('Логин', { exact: true }).fill('owner')
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  return { hold, requests, publish: () => { current = [fresh, ...current] } }
}

test('new posts wait behind a button and older pages retry without hiding existing posts', async ({ page }) => {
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

test('undo deletion restores the post without leaving the feed', async ({ page }) => {
  const { hold } = await setup(page)
  hold()
  const caption = page.getByText('Первый пост')
  await expect(caption).toBeVisible()
  await page.getByLabel('Действия с записью').click()
  await page.getByRole('button', { name: 'Удалить', exact: true }).click()
  await page.getByRole('dialog', { name: 'Удалить запись?' }).getByRole('button', { name: 'Удалить запись' }).click()
  await expect(caption).toHaveCount(0)
  await page.getByRole('button', { name: 'Отменить' }).click()
  await expect(caption).toBeVisible()
  await expect(page.getByText('Запись восстановлена.')).toBeVisible()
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
