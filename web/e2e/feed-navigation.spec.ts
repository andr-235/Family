import { expect, test, type Page } from '@playwright/test'

const postId = 'c0d0a6bf-6dc4-4bd6-9224-0ddc70868a6e'
const missingId = '0ccd09c6-ad7b-4cdf-860c-bd88d559c57a'
const accountId = 'a0e2c26c-d125-4183-80f7-1f30e2e184fd'
const album = { id: '83221c4c-9bd8-4c40-ab17-d71659f6ba65', name: 'Летний альбом', cover: null }
const token = 'fixture-auth-token'
const date = '2026-07-14T12:15:00Z'

function post(id: string, text: string) {
  return {
    id, text, author_id: accountId, created_at: date, updated_at: null, photos: [],
    event_date: null, pinned: false, hearted: false, unread_comment_id: null,
  }
}

async function setup(page: Page, albumPages = false) {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        writeText: async (value: string) => {
          document.documentElement.dataset.fixtureClipboard = value
        },
      },
    })
  })

  let text = 'Запись из второй страницы'
  const firstPage = Array.from({ length: 10 }, (_, index) => post(`first-${index}`, `Первая страница, запись ${index}`))
  const rest = Array.from({ length: 6 }, (_, index) => post(`other-${index}`, `Соседняя запись ${index}`))
  const requests: { path: string; auth?: string }[] = []
  await page.route('**/api/v1/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname
    if (path === '/api/v1/auth/login') {
      return route.fulfill({ json: { access_token: token, token_type: 'bearer', expires_at: '2099-12-09T14:35:00Z' } })
    }
    if (path === '/api/v1/me') {
      return route.fulfill({ json: { id: accountId, login: 'test-owner', role: 'owner', created_at: date } })
    }
    if (path === '/api/v1/profiles') return route.fulfill({ json: [] })
    if (path === '/api/v1/posts') {
      if (!url.searchParams.get('cursor')) {
        return route.fulfill({ json: { items: firstPage, next_cursor: 'second-page' } })
      }
      return route.fulfill({ json: { items: [{ ...post(postId, text), album }, ...rest], next_cursor: null } })
    }
    if (path === '/api/v1/albums') return route.fulfill({ json: [album] })
    if (path === `/api/v1/albums/${album.id}/posts`) {
      if (!albumPages) return route.fulfill({ json: { items: [], next_offset: null, previous_offset: null } })
      expect(url.searchParams.has('limit')).toBe(false)
      const offset = url.searchParams.get('offset')
      expect([null, '7', '0']).toContain(offset)
      const secondPage = offset === '7'
      return route.fulfill({ json: {
        items: [post(postId, secondPage ? 'Вторая страница альбома' : 'Первая страница альбома')],
        limit: 20, next_offset: secondPage ? null : 7, previous_offset: secondPage ? 0 : null,
      } })
    }
    if (path === `/api/v1/posts/${postId}` && req.method() === 'PATCH') {
      text = 'Новая подпись записи'
      return route.fulfill({ json: post(postId, text) })
    }
    if (path === `/api/v1/posts/${postId}` || path === `/api/v1/posts/${missingId}`) {
      const auth = req.headers().authorization
      requests.push({ path, auth })
      if (auth !== 'Bearer ' + token) return route.fulfill({ status: 401, json: { detail: 'Unauthorized' } })
      if (path.endsWith(missingId)) return route.fulfill({ status: 404, json: { detail: 'Not found' } })
      return route.fulfill({ json: post(postId, text) })
    }
    return route.fulfill({ status: 404, json: { detail: 'Fixture route not used' } })
  })
  return requests
}

async function signIn(page: Page) {
  await page.getByLabel('Логин', { exact: true }).fill('test-owner')
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
}

test('return from edit and album preserves the same loaded post and scroll position', async ({ page }) => {
  await setup(page)
  await page.goto('/')
  await signIn(page)
  const feed = page.getByRole('main', { name: 'Семейная лента' })
  await feed.getByRole('button', { name: 'Ещё записи' }).click()
  const card = feed.locator(`[data-post-id="${postId}"]`)
  await expect(card).toBeVisible()
  await card.evaluate((element) => element.scrollIntoView({ block: 'center' }))
  const top = () => card.evaluate((element) => element.getBoundingClientRect().top)
  const start = await top()
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(300)

  await card.getByLabel('Действия с записью').click()
  await card.getByRole('button', { name: 'Редактировать', exact: true }).click()
  await page.getByLabel('Текст или подпись к фото').fill('Новая подпись записи')
  await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
  await expect(card.getByText('Новая подпись записи', { exact: true })).toBeVisible()
  await expect.poll(async () => Math.abs((await top()) - start)).toBeLessThan(3)

  await card.getByRole('button', { name: album.name }).click()
  await expect(page.getByRole('heading', { name: album.name })).toBeVisible()
  await page.getByRole('button', { name: 'Закрыть уведомление' }).click()
  await page.getByRole('button', { name: 'Назад в ленту' }).click()
  await expect(card.getByText('Новая подпись записи', { exact: true })).toBeVisible()
  await expect.poll(async () => Math.abs((await top()) - start)).toBeLessThan(3)

  await card.getByLabel('Действия с записью').click()
  await card.getByRole('button', { name: 'Скопировать ссылку', exact: true }).click()
  await expect(page.locator('html')).toHaveAttribute('data-fixture-clipboard', new URL(`/posts/${postId}`, page.url()).href)
})

for (const id of [postId, missingId]) {
  test(`post link waits for login and opens ${id === postId ? 'the visible post' : 'an unavailable state'}`, async ({ page }) => {
    const requests = await setup(page)
    await page.goto(`/posts/${id}`)
    await expect(page.getByLabel('Логин', { exact: true })).toBeVisible()
    expect(requests).toEqual([])
    await signIn(page)
    if (id === postId) {
      await expect(page.getByText('Запись из второй страницы', { exact: true })).toBeVisible()
    } else {
      await expect(page.getByRole('alert')).toHaveText('Эта запись больше недоступна.')
    }
    expect(requests.length).toBeGreaterThan(0)
    expect(requests.every(({ path, auth }) => path.endsWith(id) && auth === 'Bearer ' + token)).toBe(true)
    await page.getByRole('button', { name: 'Назад в ленту' }).click()
    await expect(page).toHaveURL('/')
    await expect(page.getByRole('main', { name: 'Семейная лента' })).toBeVisible()
  })
}

test('album follows the offsets returned by the server, not the item count', async ({ page }) => {
  await setup(page, true)
  await page.goto('/')
  await signIn(page)
  const feed = page.getByRole('main', { name: 'Семейная лента' })
  await feed.getByRole('button', { name: 'Ещё записи' }).click()
  await feed.getByRole('button', { name: album.name }).click()
  await expect(page.getByText('Первая страница альбома')).toBeVisible()
  await page.getByRole('button', { name: 'Дальше', exact: true }).click()
  await expect(page.getByText('Вторая страница альбома')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Дальше', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Назад', exact: true }).click()
  await expect(page.getByText('Первая страница альбома')).toBeVisible()
})
