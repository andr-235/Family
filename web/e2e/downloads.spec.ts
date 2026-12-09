import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

const postId = 'c0d0a6bf-6dc4-4bd6-9224-0ddc70868a6e'
const photoId = '0ccd09c6-ad7b-4cdf-860c-bd88d559c57a'
const accountId = 'a0e2c26c-d125-4183-80f7-1f30e2e184fd'
const photoPath = `/api/v1/photos/${photoId}`
const jpeg = Buffer.from(
  '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAEAAQDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAb/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAABgf/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCLAGVxf//Z',
  'base64',
)
const original = Buffer.from('synthetic HEIC download bytes')
const zip = Buffer.from('synthetic ZIP download bytes')
const expires = '2099-12-09T14:35:00Z'

test('protected ZIP and HEIC downloads preserve bytes, names, and retry after errors', async ({
  page,
}) => {
  let zipRequests = 0
  await page.route('**/api/v1/**', async (route) => {
    const { pathname: path, searchParams } = new URL(route.request().url())
    if (path === '/api/v1/auth/login') {
      return route.fulfill({
        json: { access_token: 'fixture-only', token_type: 'bearer', expires_at: expires },
      })
    }
    expect(route.request().headers().authorization).toBe('Bearer fixture-only')
    if (path === '/api/v1/me') {
      return route.fulfill({
        json: { id: accountId, login: 'owner', role: 'owner', created_at: expires },
      })
    }
    if (path === '/api/v1/profiles') return route.fulfill({ json: [] })
    if (path === '/api/v1/posts') {
      return route.fulfill({
        json: {
          items: [
            {
              id: postId,
              author_id: accountId,
              created_at: expires,
              text: 'Фото для проверки',
              is_favorite: false,
              attachments: [
                {
                  type: 'photo',
                  photo: { id: photoId, url: photoPath, position: 1, content_type: 'image/heic' },
                },
              ],
            },
          ],
          next_cursor: null,
        },
      })
    }
    if (path === photoPath && ['display', 'preview'].includes(searchParams.get('variant') ?? '')) {
      return route.fulfill({ contentType: 'image/jpeg', body: jpeg })
    }
    if (path === photoPath) return route.fulfill({ contentType: 'image/heic', body: original })
    if (path === '/api/v1/photos/zip') {
      expect(route.request().method()).toBe('POST')
      expect(route.request().postDataJSON()).toEqual({ post_id: postId })
      if (++zipRequests === 1) return route.fulfill({ status: 429, json: { detail: 'Busy' } })
      return route.fulfill({ contentType: 'application/zip', body: zip })
    }
    return route.fulfill({ status: 404, json: { detail: 'Fixture route not used' } })
  })

  await page.goto('/')
  await page.getByLabel('Логин', { exact: true }).fill('owner')
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  const menu = page.getByLabel('Действия с записью')
  const downloadZip = page.getByRole('button', { name: 'Скачать все фото (ZIP)', exact: true })
  await menu.click()
  await downloadZip.click()
  await expect(page.getByText('Другой архив ещё скачивается. Попробуй чуть позже.')).toBeVisible()
  const zipDownload = page.waitForEvent('download')
  await downloadZip.click()
  const archive = await zipDownload
  expect(archive.suggestedFilename()).toBe(`family-${postId}.zip`)
  expect(await readFile(await archive.path())).toEqual(zip)
  await menu.click()

  await page.getByRole('button', { name: /Открыть на весь экран/ }).click()
  const dialog = page.getByRole('dialog', { name: 'Полноэкранный просмотр фото' })
  const photoDownload = page.waitForEvent('download')
  await dialog.getByRole('button', { name: 'Скачать оригинал фото' }).click()
  const photo = await photoDownload
  expect(photo.suggestedFilename()).toBe(`family-${photoId}.heic`)
  expect(await readFile(await photo.path())).toEqual(original)
})

test.describe('photo archive in a timezone ahead of UTC', () => {
  test.use({ timezoneId: 'Asia/Vladivostok' })

  test('photo archive uses its own endpoint, month filter and server offset', async ({ page }) => {
    const requests: { month: string | null; offset: string | null }[] = []
    await page.route('**/api/v1/**', async (route) => {
      const { pathname, searchParams } = new URL(route.request().url())
      if (pathname === '/api/v1/auth/login') {
        return route.fulfill({
          json: { access_token: 'fixture-only', token_type: 'bearer', expires_at: expires },
        })
      }
      if (pathname === '/api/v1/me') {
        return route.fulfill({
          json: { id: accountId, login: 'owner', role: 'owner', created_at: expires },
        })
      }
      if (pathname === '/api/v1/profiles') return route.fulfill({ json: [] })
      if (pathname === '/api/v1/posts') {
        expect(searchParams.has('archive')).toBe(false)
        expect(searchParams.has('archive_month')).toBe(false)
        return route.fulfill({ json: { items: [], next_cursor: null } })
      }
      if (pathname === '/api/v1/photo-archive') {
        expect(route.request().headers().authorization).toBe('Bearer fixture-only')
        const month = searchParams.get('month')
        const offset = searchParams.get('offset')
        requests.push({ month, offset })
        const items =
          offset === '37'
            ? [
                {
                  id: postId,
                  author_id: accountId,
                  created_at: '2026-01-31T23:30:00Z',
                  event_date: null,
                  is_favorite: false,
                  attachments: [
                    {
                      type: 'photo',
                      photo: {
                        id: photoId,
                        url: photoPath,
                        position: 1,
                        content_type: 'image/heic',
                      },
                    },
                  ],
                },
              ]
            : []
        return route.fulfill({ json: { items, next_offset: month || offset ? null : 37 } })
      }
      if (pathname === photoPath) return route.fulfill({ contentType: 'image/jpeg', body: jpeg })
      return route.fulfill({ status: 404, json: { detail: 'Fixture route not used' } })
    })

    await page.goto('/')
    await page.getByLabel('Логин', { exact: true }).fill('owner')
    await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
    await page.getByRole('button', { name: 'Войти', exact: true }).click()
    await page.getByRole('button', { name: 'Профиль', exact: true }).click()
    await page.getByRole('button', { name: 'Фотоархив', exact: true }).click()
    await page.getByRole('button', { name: 'Смотреть более ранние записи' }).click()
    const january = page.getByRole('region', { name: /январь 2026/ })
    await expect(
      january.getByRole('button', { name: /Открыть фото 1.*31 янв.*23:30/ }),
    ).toBeVisible()
    await page.getByLabel('Месяц архива').fill('2026-03')
    await page.getByRole('button', { name: 'Показать', exact: true }).click()
    await expect(page.getByText('За этот месяц фотографий нет.')).toBeVisible()
    expect(requests).toEqual([
      { month: null, offset: null },
      { month: null, offset: '37' },
      { month: '2026-03', offset: null },
    ])
  })
})

test('profile and album download the correct ZIP with the shared hook', async ({ page }) => {
  const name = 'Альбом для скачивания'
  const albumId = 'c801447e-bc75-4db0-922e-b4579909e64c'
  await page.route('**/api/v1/**', async (route) => {
    const req = route.request()
    const { pathname: path } = new URL(req.url())
    if (path === '/api/v1/auth/login') {
      return route.fulfill({
        json: { access_token: 'fixture-only', token_type: 'bearer', expires_at: expires },
      })
    }
    expect(req.headers().authorization).toBe('Bearer fixture-only')
    if (path === '/api/v1/me') {
      return route.fulfill({
        json: { id: accountId, login: 'owner', role: 'owner', created_at: expires },
      })
    }
    if (path === '/api/v1/profiles') return route.fulfill({ json: [] })
    if (path === '/api/v1/posts') return route.fulfill({ json: { items: [], next_cursor: null } })
    if (path === '/api/v1/albums')
      return route.fulfill({ json: [{ id: albumId, name, cover: null }] })
    if (path === '/api/v1/albums/' + albumId + '/posts') {
      return route.fulfill({ json: { items: [], previous_offset: null, next_offset: null } })
    }
    if (path === '/api/v1/export.zip' || path === '/api/v1/photos/zip') {
      expect(req.method()).toBe(path.endsWith('export.zip') ? 'GET' : 'POST')
      if (path.endsWith('photos/zip')) expect(req.postDataJSON()).toEqual({ album_id: albumId })
      return route.fulfill({ contentType: 'application/zip', body: zip })
    }
    return route.fulfill({ status: 404, json: { detail: 'Fixture route not used' } })
  })

  await page.goto('/')
  await page.getByLabel('Логин', { exact: true }).fill('owner')
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await page.getByRole('button', { name: 'Профиль', exact: true }).click()
  let download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Экспорт семьи', exact: true }).click()
  expect((await download).suggestedFilename()).toBe('family-export.zip')

  await page.getByRole('button', { name: 'Альбомы', exact: true }).click()
  await page.getByRole('button', { name, exact: true }).click()
  download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Скачать фото альбома (ZIP)', exact: true }).click()
  expect((await download).suggestedFilename()).toBe('family-album-' + albumId + '.zip')
})
