import { expect, test } from '@playwright/test'

const accountId = 'a0e2c26c-d125-4183-80f7-1f30e2e184fd'
const photoId = '0ccd09c6-ad7b-4cdf-860c-bd88d559c57a'
const videoId = 'c0d0a6bf-6dc4-4bd6-9224-0ddc70868a6e'
const expires = '2099-12-09T14:35:00Z'
const png = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAAEUlEQVR4nGP8z4AATEhsPBwAM9EBBzDn4UwAAAAASUVORK5CYII=',
  'base64',
)

for (const { withVideo, failure } of [
  { withVideo: false, failure: 503 },
  { withVideo: true, failure: 503 },
  { withVideo: true, failure: 404 },
]) {
  test(`post retries media conditionally (video=${withVideo}, status=${failure})`, async ({
    page,
  }) => {
    const calls: string[] = []
    await page.route('**/api/v1/**', async (route) => {
      const request = route.request()
      const path = new URL(request.url()).pathname
      if (path === '/api/v1/auth/login') {
        return route.fulfill({
          json: { access_token: 'fixture-only', token_type: 'bearer', expires_at: expires },
        })
      }
      if (path === '/api/v1/me') {
        return route.fulfill({
          json: { id: accountId, login: 'owner', role: 'owner', created_at: expires },
        })
      }
      if (path === '/api/v1/profiles') return route.fulfill({ json: [] })
      if (path === '/api/v1/photos') {
        expect(request.method()).toBe('POST')
        expect(request.headers()['content-type']).toMatch(/^multipart\/form-data/)
        expect(request.postData()).toContain('name="file"')
        calls.push('upload')
        return route.fulfill({ status: 201, json: { photo_id: photoId, expires_at: expires } })
      }
      if (path === '/api/v1/videos') {
        expect(withVideo).toBe(true)
        expect(request.method()).toBe('POST')
        expect(request.headers()['content-type']).toMatch(/^multipart\/form-data/)
        expect(request.postData()).toContain('name="file"')
        calls.push('video')
        return route.fulfill({ status: 201, json: { video_id: videoId, expires_at: expires } })
      }
      if (path === '/api/v1/posts' && request.method() === 'POST') {
        expect(request.headers()['content-type']).toMatch(/^application\/json/)
        expect(request.postDataJSON()).toEqual({
          text: 'Фото для проверки',
          attachments: [
            { type: 'photo', id: photoId },
            ...(withVideo ? [{ type: 'video', id: videoId }] : []),
          ],
        })
        calls.push('publish')
        if (calls.filter((call) => call === 'publish').length === 1)
          return route.fulfill({ status: failure, json: { detail: 'Temporary' } })
        return route.fulfill({ status: 201, json: { id: 'fixture-post' } })
      }
      if (path === '/api/v1/posts') return route.fulfill({ json: { items: [], next_cursor: null } })
      return route.fulfill({ status: 404, json: { detail: 'Fixture route not used' } })
    })

    await page.goto('/')
    await page.getByLabel('Логин', { exact: true }).fill('owner')
    await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
    await page.getByRole('button', { name: 'Войти', exact: true }).click()
    await page.getByRole('button', { name: 'Новая запись', exact: true }).click()
    await page.getByLabel('Текст или подпись к фото').fill('Фото для проверки')
    await page
      .getByLabel('Добавить фото')
      .setInputFiles({ name: 'fixture.png', mimeType: 'image/png', buffer: png })
    if (withVideo) {
      await page.getByLabel('Добавить видео').setInputFiles({
        name: 'fixture.mp4',
        mimeType: 'video/mp4',
        buffer: Buffer.from('mock video'),
      })
    }
    await page.getByRole('button', { name: 'Опубликовать', exact: true }).click()
    await page.getByRole('button', { name: 'Повторить отправку', exact: true }).click()
    await expect(page.getByText('Запись опубликована.')).toBeVisible()
    const uploads = ['upload', ...(withVideo ? ['video'] : [])]
    expect(calls).toEqual([...uploads, 'publish', ...(failure === 404 ? uploads : []), 'publish'])
  })
}
