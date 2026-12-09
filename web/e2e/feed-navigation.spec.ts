import { expect, test, type Page } from '@playwright/test'

const postId = 'c0d0a6bf-6dc4-4bd6-9224-0ddc70868a6e'
const missingId = '0ccd09c6-ad7b-4cdf-860c-bd88d559c57a'
const photoId = '510af7cd-89c4-4f75-8887-a47a977f123e'
const secondPhotoId = 'c233746f-f784-458e-85e9-b043e975e155'
const videoId = 'fe441e65-bece-4a07-9bf7-c376441ae3db'
const accountId = 'a0e2c26c-d125-4183-80f7-1f30e2e184fd'
const album = { id: '83221c4c-9bd8-4c40-ab17-d71659f6ba65', name: 'Летний альбом', cover: null }
const token = 'fixture-auth-token'
const date = '2026-07-14T12:15:00Z'

function post(id: string, text: string) {
  return {
    id,
    text,
    author_id: accountId,
    created_at: date,
    updated_at: null,
    attachments: [],
    event_date: null,
    pinned: false,
    like: null,
    unread_comment_id: null,
  }
}

const attachments = [
  {
    type: 'photo',
    photo: {
      id: photoId,
      position: 0,
      url: `/api/v1/photos/${photoId}`,
      sha256: null,
      content_type: 'image/png',
    },
  },
  {
    type: 'video',
    video: {
      id: videoId,
      url: `/api/v1/videos/${videoId}`,
      content_type: 'video/mp4',
      size_bytes: 100,
      duration_ms: 5000,
    },
  },
]
const png = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAAEUlEQVR4nGP8z4AATEhsPBwAM9EBBzDn4UwAAAAASUVORK5CYII=',
  'base64',
)

async function setup(page: Page, albumPages = false, twoPhotos = false) {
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
  let newPost: ReturnType<typeof post> | undefined
  let eventDate: string | null = '2024-02-29'
  let albumId: string | null = null
  let postAttachments = twoPhotos
    ? [
        ...attachments,
        {
          type: 'photo',
          photo: {
            id: secondPhotoId,
            position: 2,
            url: '/api/v1/photos/' + secondPhotoId,
            sha256: null,
            content_type: 'image/png',
          },
        },
      ]
    : attachments
  const firstPage = Array.from({ length: 10 }, (_, index) =>
    post(`first-${index}`, `Первая страница, запись ${index}`),
  )
  const rest = Array.from({ length: 6 }, (_, index) =>
    post(`other-${index}`, `Соседняя запись ${index}`),
  )
  const requests: { path: string; auth?: string }[] = []
  await page.route('**/api/v1/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname
    if (path === '/api/v1/auth/login') {
      return route.fulfill({
        json: { access_token: token, token_type: 'bearer', expires_at: '2099-12-09T14:35:00Z' },
      })
    }
    if (path === '/api/v1/me') {
      return route.fulfill({
        json: { id: accountId, login: 'test-owner', role: 'owner', created_at: date },
      })
    }
    if (path === '/api/v1/profiles') return route.fulfill({ json: [] })
    if (path === '/api/v1/posts') {
      if (!url.searchParams.get('cursor')) {
        return route.fulfill({
          json: {
            items: newPost ? [newPost, ...firstPage] : firstPage,
            next_cursor: 'second-page',
          },
        })
      }
      return route.fulfill({
        json: {
          items: [
            { ...post(postId, text), event_date: eventDate, attachments: postAttachments },
            ...rest,
          ],
          next_cursor: null,
          albums_by_post: { [postId]: album },
        },
      })
    }
    if (path === `/api/v1/photos/${photoId}` || path === `/api/v1/photos/${secondPhotoId}`) {
      return route.fulfill({ contentType: 'image/jpeg', body: png })
    }
    if (path === `/api/v1/albums/${album.id}` && req.method() === 'PATCH') {
      return route.fulfill({ json: { id: album.id, name: album.name } })
    }
    if (path === '/api/v1/albums') return route.fulfill({ json: [album] })
    if (path === `/api/v1/albums/${album.id}/posts`) {
      if (!albumPages)
        return route.fulfill({ json: { items: [], next_offset: null, previous_offset: null } })
      expect(url.searchParams.has('limit')).toBe(false)
      const offset = url.searchParams.get('offset')
      expect([null, '7', '0']).toContain(offset)
      const secondPage = offset === '7'
      return route.fulfill({
        json: {
          items: [
            {
              ...post(postId, secondPage ? 'Вторая страница альбома' : 'Первая страница альбома'),
              attachments,
            },
          ],
          limit: 20,
          next_offset: secondPage ? null : 7,
          previous_offset: secondPage ? 0 : null,
        },
      })
    }
    if (path === `/api/v1/posts/${postId}` && req.method() === 'PATCH') {
      const body = req.postDataJSON()
      if ('album_id' in body) {
        albumId = body.album_id
      } else if (twoPhotos) {
        expect(body).toEqual({
          attachments: [
            { type: 'photo', id: photoId },
            { type: 'video', id: videoId },
          ],
        })
        postAttachments = attachments
      } else {
        expect(body).toEqual({ text: 'Новая подпись записи', event_date: null })
        text = 'Новая подпись записи'
        eventDate = null
      }
      return route.fulfill({
        json: {
          ...post(postId, text),
          event_date: eventDate,
          attachments: postAttachments,
          album_id: albumId,
        },
      })
    }
    if (path === `/api/v1/posts/${postId}` || path === `/api/v1/posts/${missingId}`) {
      const auth = req.headers().authorization
      requests.push({ path, auth })
      if (auth !== 'Bearer ' + token)
        return route.fulfill({ status: 401, json: { detail: 'Unauthorized' } })
      if (path.endsWith(missingId))
        return route.fulfill({ status: 404, json: { detail: 'Not found' } })
      return route.fulfill({
        json: { ...post(postId, text), event_date: eventDate, album_id: albumId },
      })
    }
    return route.fulfill({ status: 404, json: { detail: 'Fixture route not used' } })
  })
  return {
    requests,
    publish: () => {
      newPost = {
        ...post('f9940538-cdc4-4db0-922e-b4579909e64c', 'Новая запись второго участника'),
        created_at: '2026-07-15T12:15:00Z',
      }
    },
  }
}

async function signIn(page: Page) {
  await page.getByLabel('Логин', { exact: true }).fill('test-owner')
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
}

test('return from edit and album preserves scroll and checks for new posts', async ({ page }) => {
  const { publish } = await setup(page)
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
  await expect(page.getByRole('button', { name: 'Убрать фото 1' })).toBeVisible()
  await expect(page.getByText('Прикреплено видео')).toBeVisible()
  await page.getByLabel('Текст или подпись к фото').fill('Новая подпись записи')
  await page.getByRole('button', { name: 'Убрать дату' }).click()
  await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
  await expect(card.getByText('Новая подпись записи', { exact: true })).toBeVisible()
  await expect.poll(async () => Math.abs((await top()) - start)).toBeLessThan(3)

  await card.getByRole('button', { name: album.name }).click()
  await expect(page.getByRole('heading', { name: album.name })).toBeVisible()
  publish()
  await page.getByRole('button', { name: 'Назад в ленту' }).click()
  await expect(feed.getByRole('button', { name: 'Новые записи', exact: true })).toBeVisible()
  await expect(feed.getByText('Новая запись второго участника')).toHaveCount(0)
  await expect(card.getByText('Новая подпись записи', { exact: true })).toBeVisible()
  await expect.poll(async () => Math.abs((await top()) - start)).toBeLessThan(3)

  await card.getByLabel('Действия с записью').click()
  await card.getByRole('button', { name: 'Скопировать ссылку', exact: true }).click()
  await expect(page.locator('html')).toHaveAttribute(
    'data-fixture-clipboard',
    new URL(`/posts/${postId}`, page.url()).href,
  )
})

for (const id of [postId, missingId]) {
  test(`post link waits for login and opens ${id === postId ? 'the visible post' : 'an unavailable state'}`, async ({
    page,
  }) => {
    const { requests } = await setup(page)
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
    expect(
      requests.every(({ path, auth }) => path.endsWith(id) && auth === 'Bearer ' + token),
    ).toBe(true)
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
  await expect(page.getByRole('button', { name: 'Добавить записи', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Дальше', exact: true }).click()
  await expect(page.getByText('Вторая страница альбома')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Дальше', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Назад', exact: true }).click()
  await expect(page.getByText('Первая страница альбома')).toBeVisible()
})

test('album cover selection and reset both use the album PATCH', async ({ page }) => {
  await setup(page, true)
  await page.goto('/')
  await signIn(page)
  const feed = page.getByRole('main', { name: 'Семейная лента' })
  await feed.getByRole('button', { name: 'Ещё записи' }).click()
  await feed.getByRole('button', { name: album.name }).click()

  for (const [label, expectedId] of [
    [/Первая страница альбома.*фото/, photoId],
    ['Автоматически', null],
  ] as const) {
    await page.getByRole('button', { name: 'Обложка', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: 'Обложка альбома' })
    await dialog.getByRole('radio', { name: label }).check()
    const sent = page.waitForRequest(
      (req) =>
        req.method() === 'PATCH' && new URL(req.url()).pathname === `/api/v1/albums/${album.id}`,
    )
    await dialog.getByRole('button', { name: 'Сохранить', exact: true }).click()
    expect((await sent).postDataJSON()).toEqual({ cover_photo_id: expectedId })
    await expect(dialog).not.toBeVisible()
  }
})

test('a single post can still be assigned from its feed menu', async ({ page }) => {
  await setup(page)
  await page.goto('/')
  await signIn(page)
  const feed = page.getByRole('main', { name: 'Семейная лента' })
  await feed.getByRole('button', { name: 'Ещё записи' }).click()
  const card = feed.locator(`[data-post-id="${postId}"]`)
  await card.getByLabel('Действия с записью').click()
  await card.getByRole('button', { name: 'В альбом…' }).click()
  const dialog = page.getByRole('dialog', { name: 'Альбом записи' })
  await dialog.getByLabel('Выбрать альбом').selectOption(album.id)
  const sent = page.waitForRequest(
    (req) => req.method() === 'PATCH' && new URL(req.url()).pathname === `/api/v1/posts/${postId}`,
  )
  await dialog.getByRole('button', { name: 'Сохранить', exact: true }).click()
  expect((await sent).postDataJSON()).toEqual({ album_id: album.id })
  await expect(dialog).not.toBeVisible()
})

test('album cover picker uses the same server offsets as the album', async ({ page }) => {
  await setup(page, true)
  await page.goto('/')
  await signIn(page)
  const feed = page.getByRole('main', { name: 'Семейная лента' })
  await feed.getByRole('button', { name: 'Ещё записи' }).click()
  await feed.getByRole('button', { name: album.name }).click()
  await page.getByRole('button', { name: 'Обложка' }).click()
  const dialog = page.getByRole('dialog', { name: 'Обложка альбома' })
  await expect(dialog.getByRole('radio', { name: /Первая страница альбома.*фото/ })).toBeVisible()
  await dialog.getByRole('button', { name: 'Дальше' }).click()
  await expect(dialog.getByRole('radio', { name: /Вторая страница альбома.*фото/ })).toBeVisible()
  await dialog.getByRole('button', { name: 'Назад' }).click()
  await expect(dialog.getByRole('radio', { name: /Первая страница альбома.*фото/ })).toBeVisible()
})

test('the carousel still shows a photo after removing the selected one', async ({ page }) => {
  await setup(page, false, true)
  await page.goto('/')
  await signIn(page)
  const feed = page.getByRole('main', { name: 'Семейная лента' })
  await feed.getByRole('button', { name: 'Ещё записи' }).click()
  const card = feed.locator('[data-post-id="' + postId + '"]')
  await expect(card.getByRole('img', { name: 'Фото 1 из 2' })).toBeVisible()
  const stack = card.locator('.feed-photo-stack')
  await stack.dispatchEvent('pointerdown', {
    isPrimary: true,
    pointerId: 1,
    pointerType: 'touch',
    clientX: 180,
  })
  await stack.dispatchEvent('pointerup', {
    isPrimary: true,
    pointerId: 1,
    pointerType: 'touch',
    clientX: 60,
  })
  await expect(card.locator('.feed-photo-count')).toHaveText('2 из 2')
  await card.getByLabel('Действия с записью').click()
  await card.getByRole('button', { name: 'Редактировать', exact: true }).click()
  await page.getByRole('button', { name: 'Убрать фото 2', exact: true }).click()
  await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
  await expect(card.getByRole('img', { name: 'Фото 1 из 1' })).toBeVisible()
})

test('search preserves filters and results after opening a post, and follows the server offset', async ({
  page,
}) => {
  await setup(page)
  const offsets: (string | null)[] = []
  await page.route(/\/api\/v1\/posts\/search(?:\?|$)/u, async (route) => {
    const { searchParams } = new URL(route.request().url())
    const offset = searchParams.get('offset')
    offsets.push(offset)
    expect(searchParams.get('q')).toBe('море')
    expect(searchParams.has('limit')).toBe(false)
    return route.fulfill({
      json: {
        items: [post(offset ? missingId : postId, offset ? 'Вторая находка' : 'Первая находка')],
        next_offset: offset ? null : 37,
      },
    })
  })

  await page.goto('/')
  await signIn(page)
  await page.getByRole('button', { name: 'Поиск по записям' }).click()
  const query = page.getByRole('searchbox', { name: 'Слова в записи' })
  const find = page.getByRole('button', { name: 'Найти', exact: true })
  await find.click()
  await expect(page.getByRole('alert')).toHaveText('Укажи слово, дату или альбом.')
  await query.fill('море')
  await find.click()
  await page.getByRole('button', { name: /Первая находка/ }).click()
  await expect(page.getByText('Запись из второй страницы')).toBeVisible()
  await page.getByRole('button', { name: 'Назад к поиску' }).click()
  await expect(query).toHaveValue('море')
  await expect(page.getByRole('button', { name: /Первая находка/ })).toBeVisible()
  await page.getByRole('button', { name: 'Ещё записи', exact: true }).click()
  await expect(page.getByRole('button', { name: /Вторая находка/ })).toBeVisible()
  expect(offsets).toEqual([null, '37'])
})

test('a direct post link can retry a temporary failure without signing in again', async ({
  page,
}) => {
  await setup(page)
  let attempts = 0
  await page.route(`**/api/v1/posts/${postId}`, async (route) => {
    attempts++
    if (attempts === 1) return route.fulfill({ status: 503, json: { detail: 'Temporary' } })
    return route.fallback()
  })

  await page.goto(`/posts/${postId}`)
  await signIn(page)
  await expect(page.getByRole('alert')).toHaveText('Не удалось загрузить запись.')
  await page.getByRole('button', { name: 'Повторить', exact: true }).click()
  await expect(page.getByText('Запись из второй страницы')).toBeVisible()
  expect(attempts).toBe(2)
})

test('a like changed in an album is immediately correct in the retained feed', async ({ page }) => {
  await setup(page)
  const entry = { ...post(postId, 'Запись в альбоме'), author_id: missingId }
  let like: string | null = null
  const actions: string[] = []
  await page.route(/\/api\/v1\/posts(?:\?|$)/u, (route) =>
    route.fulfill({
      json: { items: [{ ...entry, like }], next_cursor: null, albums_by_post: { [postId]: album } },
    }),
  )
  await page.route(`**/api/v1/albums/${album.id}/posts`, (route) =>
    route.fulfill({
      json: { items: [{ ...entry, like }], next_offset: null, previous_offset: null },
    }),
  )
  await page.route(`**/api/v1/likes/posts/${postId}`, async (route) => {
    const method = route.request().method()
    actions.push(method)
    like = method === 'PUT' ? route.request().postDataJSON().type : null
    return route.fulfill({ status: 204 })
  })

  await page.goto('/')
  const feed = page.getByRole('main', { name: 'Семейная лента' })
  await signIn(page)
  await feed.getByRole('button', { name: album.name }).click()
  const albumScreen = page
    .getByRole('main')
    .filter({ has: page.getByRole('heading', { name: album.name }) })
  await albumScreen.getByLabel('Выбрать тип лайка').click()
  await albumScreen
    .getByRole('group', { name: 'Тип лайка' })
    .getByRole('button', { name: 'Смешно' })
    .click()
  await expect(albumScreen.getByRole('button', { name: 'Смешно', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await albumScreen.getByRole('button', { name: 'Назад в ленту' }).click()
  const reaction = feed.getByRole('button', { name: 'Смешно', exact: true })
  await expect(reaction).toHaveAttribute('aria-pressed', 'true')
  await reaction.click()
  await expect(feed.getByRole('button', { name: 'Нравится', exact: true })).toHaveAttribute(
    'aria-pressed',
    'false',
  )
  expect(actions).toEqual(['PUT', 'DELETE'])
})

test('repeating search on a temporary failure keeps valid results and never resurfaces a gone post', async ({
  page,
}) => {
  await setup(page)
  let attempts = 0
  await page.route(/\/api\/v1\/posts\/search(?:\?|$)/u, async (route) => {
    attempts++
    if (attempts === 2) return route.fulfill({ status: 503, json: { detail: 'Temporary' } })
    const visible = post(postId, 'Доступная запись')
    const gone = post(missingId, 'Удалённая запись')
    return route.fulfill({
      json: { items: attempts === 1 ? [gone, visible] : [visible], next_offset: null },
    })
  })

  await page.goto('/')
  await signIn(page)
  await page.getByRole('button', { name: 'Поиск по записям' }).click()
  const find = page.getByRole('button', { name: 'Найти', exact: true })
  const gone = page.getByRole('button', { name: /Удалённая запись/ })
  const visible = page.getByRole('button', { name: /Доступная запись/ })
  await page.getByRole('searchbox', { name: 'Слова в записи' }).fill('запись')
  await find.click()
  await gone.click()
  await expect(page.getByRole('alert')).toHaveText('Эта запись больше недоступна.')
  await page.getByRole('button', { name: 'Назад к поиску' }).click()
  await find.click()
  await expect(page.getByRole('alert')).toHaveText('Не удалось загрузить результаты.')
  await expect(gone).toHaveCount(0)
  await expect(visible).toBeVisible()
  await page.getByRole('button', { name: 'Повторить', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(visible).toBeVisible()
  await expect(gone).toHaveCount(0)
  expect(attempts).toBe(3)
})
