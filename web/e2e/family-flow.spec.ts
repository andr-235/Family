import { randomUUID } from 'node:crypto'
import { devices, expect, test, type Page } from '@playwright/test'

import { videoFile } from './video-fixture'

const password = 'family-browser-ci-test-password'
const caption = 'Синтетическое фото для браузерной проверки'
const png = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAAEUlEQVR4nGP8z4AATEhsPBwAM9EBBzDn4UwAAAAASUVORK5CYII=',
  'base64',
)

async function fillCredentials(page: Page, login: string) {
  await page.getByLabel('Логин', { exact: true }).fill(login)
  await page.getByLabel('Пароль', { exact: true }).fill(password)
}

async function signIn(page: Page, login: string) {
  await fillCredentials(page, login)
  const loginResponse = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === '/api/v1/auth/login' &&
      response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  const response = await loginResponse
  expect(response.status()).toBe(200)
  const { access_token }: { access_token: string } = await response.json()
  await expect(page.getByRole('navigation', { name: 'Основная навигация' })).toBeVisible()
  return { Authorization: `Bearer ${access_token}` }
}

function testPost(page: Page) {
  return page.getByRole('article', { name: 'Запись' }).filter({ hasText: caption })
}

async function expectPhoto(page: Page) {
  const photo = testPost(page).getByRole('img', { name: 'Фото 1 из 1' })
  await expect(photo).toBeVisible()
  await expect(photo).toHaveJSProperty('naturalWidth', 4)
}

test('two family accounts invite, publish a photo, and permanently delete the post', async ({
  page: owner,
  browser,
  baseURL,
}) => {
  if (!baseURL || new URL(baseURL).hostname !== '127.0.0.1') {
    throw new Error('Set FAMILY_E2E_ORIGIN to an isolated loopback Compose test stack.')
  }

  const ownerHeaders = await test.step('Owner signs in and requests an invitation', async () => {
    await owner.goto('/')
    const headers = await signIn(owner, 'e2e-owner')
    await owner.getByRole('button', { name: 'Профиль', exact: true }).click()
    await owner.getByRole('button', { name: 'Пригласить', exact: true }).click()
    return headers
  })
  const link = owner.getByLabel('Ссылка-приглашение')
  await expect(owner.getByRole('button', { name: 'Скопировать ссылку', exact: true })).toBeVisible()
  await expect(link).not.toBeVisible()
  await owner.getByText('Показать ссылку', { exact: true }).click()
  await expect(link).toBeVisible()
  const invitation = new URL(await link.inputValue())
  expect(invitation.origin).toBe(new URL(baseURL).origin)

  const memberContext = await browser.newContext({
    ...devices['Pixel 7'],
    reducedMotion: 'reduce',
    baseURL,
  })
  try {
    const member = await memberContext.newPage()
    const memberHeaders =
      await test.step('Invited member registers and signs in independently', async () => {
        await member.goto(invitation.href)
        await fillCredentials(member, 'e2e-member')
        await member.getByRole('button', { name: 'Создать аккаунт', exact: true }).click()
        await expect(member.getByRole('button', { name: 'Войти', exact: true })).toBeVisible()
        return signIn(member, 'e2e-member')
      })

    const { postUrl, photoUrl } =
      await test.step('Owner publishes a photo visible to both family members', async () => {
        await owner.getByRole('button', { name: 'Лента', exact: true }).click()
        await owner.getByRole('button', { name: 'Новая запись', exact: true }).click()
        await owner.getByLabel('Текст или подпись к фото').fill(caption)
        await owner.getByLabel('Добавить фото').setInputFiles({
          name: 'synthetic.png',
          mimeType: 'image/png',
          buffer: png,
        })
        const publishResponse = owner.waitForResponse(
          (response) =>
            new URL(response.url()).pathname === '/api/v1/posts' &&
            response.request().method() === 'POST',
        )
        await owner.getByRole('button', { name: 'Опубликовать', exact: true }).click()
        const response = await publishResponse
        expect(response.status()).toBe(201)
        const published: { id: string; attachments: { type: string; photo?: { url: string } }[] } =
          await response.json()
        const photoUrl = published.attachments.find((attachment) => attachment.type === 'photo')
          ?.photo?.url
        expect(photoUrl).toMatch(/^\/api\/v1\/photos\/[0-9a-f-]+$/u)
        if (!photoUrl) throw new Error('Published photo URL missing')
        await expectPhoto(owner)
        await member.reload()
        await signIn(member, 'e2e-member')
        await expectPhoto(member)
        return { postUrl: `/api/v1/posts/${published.id}`, photoUrl }
      })

    await test.step('Both accounts can access the direct post and original URLs before deletion', async () => {
      for (const [page, headers] of [
        [owner, ownerHeaders],
        [member, memberHeaders],
      ] as const) {
        expect((await page.request.get(postUrl, { headers })).status()).toBe(200)
        const original = await page.request.get(photoUrl, { headers })
        expect(original.status()).toBe(200)
        expect(await original.body()).toEqual(png)
      }
    })

    await test.step('The member can find the post and view storage usage', async () => {
      await member.getByRole('button', { name: 'Поиск по записям' }).click()
      await member.getByRole('searchbox', { name: 'Слова в записи' }).fill('Синтетическое')
      await member.getByRole('button', { name: 'Найти', exact: true }).click()
      await member.getByRole('button', { name: new RegExp(caption) }).click()
      await expectPhoto(member)
      await member.getByRole('button', { name: 'Назад к поиску' }).click()
      await expect(member.getByRole('searchbox', { name: 'Слова в записи' })).toHaveValue(
        'Синтетическое',
      )
      await member.getByRole('button', { name: 'Назад в ленту' }).click()
      await member.getByRole('button', { name: 'Профиль', exact: true }).click()
      await member.getByRole('button', { name: 'Место в хранилище' }).click()
      const report = member.getByRole('region', { name: 'Оригиналы фото и видео' })
      await expect(report.getByText('Всего оригиналов')).toBeVisible()
      await expect(report.getByText(png.length + ' Б', { exact: true })).toHaveCount(2)
    })

    await test.step('Deletion immediately hides the post from both feeds', async () => {
      await testPost(owner).getByLabel('Действия с записью').click()
      await testPost(owner).getByRole('button', { name: 'Удалить', exact: true }).click()
      await owner
        .getByRole('dialog', { name: 'Удалить запись?' })
        .getByRole('button', { name: 'Удалить запись', exact: true })
        .click()
      await expect(testPost(owner)).toHaveCount(0)
      await member.reload()
      await signIn(member, 'e2e-member')
      await expect(
        member.getByText('Пока нет записей. Здесь будут ваши семейные фото и истории.', {
          exact: true,
        }),
      ).toBeVisible()
      await expect(testPost(member)).toHaveCount(0)
    })
    await test.step('The old post and original URLs now return 404 for both accounts', async () => {
      for (const [page, headers] of [
        [owner, ownerHeaders],
        [member, memberHeaders],
      ] as const) {
        expect((await page.request.get(postUrl, { headers })).status()).toBe(404)
        expect((await page.request.get(photoUrl, { headers })).status()).toBe(404)
      }
    })
    await test.step('Two accounts exchange chat messages without reloading', async () => {
      const firstText = 'Первое тестовое сообщение'
      const secondText = 'Ответ второго участника'
      for (const page of [owner, member]) {
        await page.getByRole('button', { name: /^Чат(?:\s|$)/u }).click()
        await expect(page.getByText('Сообщений пока нет')).toBeVisible()
      }
      await owner.getByRole('textbox', { name: 'Сообщение', exact: true }).fill(firstText)
      await owner.getByRole('button', { name: 'Отправить', exact: true }).click()
      await member.bringToFront()
      await expect(member.getByRole('log').getByText(firstText, { exact: true })).toBeVisible()
      await expect(owner.getByRole('log').getByText('Прочитано', { exact: true })).toBeVisible()

      await member.getByRole('textbox', { name: 'Сообщение', exact: true }).fill(secondText)
      await member.getByRole('button', { name: 'Отправить', exact: true }).click()
      await expect(owner.getByRole('log').getByText(secondText, { exact: true })).toBeVisible()
      const response = await owner.request.get('/api/v1/chat/messages?after=0', {
        headers: ownerHeaders,
      })
      expect(response.status()).toBe(200)
      const { items }: { items: { text: string }[] } = await response.json()
      expect(items.map(({ text }) => text)).toEqual([firstText, secondText])

      const message = (page: Page, text: string) =>
        page
          .getByRole('log')
          .getByRole('article')
          .filter({
            has: page.getByText(text, { exact: true }),
          })
      const replyText = 'Ответ с цитатой'
      const actions = (page: Page, text: string) =>
        message(page, text)
          .filter({ hasNotText: replyText })
          .getByRole('button', { name: 'Действия с сообщением', exact: true })

      await actions(member, firstText).click()
      await member.getByRole('button', { name: 'Ответить', exact: true }).click()
      await member.getByRole('textbox', { name: 'Сообщение', exact: true }).fill(replyText)
      await member.getByRole('button', { name: 'Отправить', exact: true }).click()
      const memberReply = message(member, replyText)
      const ownerReply = message(owner, replyText)
      await expect(ownerReply.getByRole('button', { name: firstText, exact: true })).toBeVisible()

      const editedText = 'Первое сообщение после правки'
      await actions(owner, firstText).click()
      await owner.getByRole('button', { name: 'Изменить', exact: true }).click()
      await owner.getByRole('textbox', { name: 'Сообщение', exact: true }).fill(editedText)
      await owner.getByRole('button', { name: 'Сохранить', exact: true }).click()
      await expect(memberReply.getByRole('button', { name: editedText, exact: true })).toBeVisible()

      await actions(owner, editedText).click()
      await owner.getByRole('button', { name: 'Удалить', exact: true }).click()
      await owner
        .getByRole('dialog', { name: 'Удалить сообщение?' })
        .getByRole('button', { name: 'Удалить', exact: true })
        .click()
      for (const [page, reply] of [
        [owner, ownerReply],
        [member, memberReply],
      ] as const) {
        await expect(message(page, editedText)).toHaveCount(0)
        await expect(reply.getByText('Сообщение удалено', { exact: true })).toBeVisible()
      }
    })

    await test.step('Chat photo stays private until the message is sent', async () => {
      const upload = owner.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === '/api/v1/photos' &&
          response.request().method() === 'POST',
      )
      await owner.getByLabel('Добавить фото', { exact: true }).setInputFiles({
        name: 'chat-synthetic.png',
        mimeType: 'image/png',
        buffer: png,
      })
      const uploaded = await upload
      expect(uploaded.status()).toBe(201)
      const { photo_id }: { photo_id: string } = await uploaded.json()
      const photoPath = '/api/v1/photos/' + photo_id
      expect((await member.request.get(photoPath, { headers: memberHeaders })).status()).toBe(404)

      const text = 'Фото только в чате'
      await owner.getByRole('textbox', { name: 'Сообщение', exact: true }).fill(text)
      await owner.getByRole('button', { name: 'Отправить', exact: true }).click()
      const message = member.getByRole('log').getByRole('article').filter({ hasText: text })
      await message.getByRole('button', { name: 'Открыть фото 1 из 1', exact: true }).click()
      const viewer = member.getByRole('dialog', { name: 'Полноэкранный просмотр фото' })
      await expect(viewer.getByRole('img', { name: 'Фото 1 из 1' })).toHaveJSProperty(
        'naturalWidth',
        4,
      )
      await viewer.getByRole('button', { name: 'Закрыть фото', exact: true }).click()
      expect((await member.request.get(photoPath, { headers: memberHeaders })).status()).toBe(200)
      expect((await member.request.get(photoPath)).status()).toBe(401)
      const publishedUploadPath = '/api/v1/photos/uploads/' + photo_id
      expect(
        (await owner.request.delete(publishedUploadPath, { headers: ownerHeaders })).status(),
      ).toBe(204)
      expect((await member.request.get(photoPath, { headers: memberHeaders })).status()).toBe(200)
      await owner.getByRole('button', { name: 'Отправить', exact: true }).blur()

      const staged = await owner.request.post('/api/v1/photos', {
        headers: ownerHeaders,
        multipart: { file: { name: 'discard.png', mimeType: 'image/png', buffer: png } },
      })
      expect(staged.status()).toBe(201)
      const pendingId: string = (await staged.json()).photo_id
      const pendingPath = '/api/v1/photos/uploads/' + pendingId
      const pendingFile = '/api/v1/photos/' + pendingId
      expect((await member.request.delete(pendingPath, { headers: memberHeaders })).status()).toBe(
        204,
      )
      expect((await owner.request.get(pendingFile, { headers: ownerHeaders })).status()).toBe(200)
      expect((await owner.request.delete(pendingPath, { headers: ownerHeaders })).status()).toBe(
        204,
      )
      expect((await owner.request.get(pendingFile, { headers: ownerHeaders })).status()).toBe(404)
      const rejected = await owner.request.post('/api/v1/chat/messages', {
        headers: ownerHeaders,
        data: { id: randomUUID(), attachments: [{ type: 'photo', id: pendingId }] },
      })
      expect(rejected.status()).toBe(404)
      expect(await rejected.json()).toMatchObject({ unavailable_photo_ids: [pendingId] })
    })

    await test.step('Chat video is private until it is sent, and plays for the other member', async () => {
      const upload = owner.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === '/api/v1/videos' &&
          response.request().method() === 'POST',
      )
      await owner.getByLabel('Добавить видео', { exact: true }).setInputFiles(videoFile(1))
      const staged = await upload
      expect(staged.status(), await staged.text()).toBe(201)
      const { video_id }: { video_id: string } = await staged.json()
      const path = '/api/v1/videos/' + video_id
      const discard = '/api/v1/videos/uploads/' + video_id
      expect((await member.request.get(path, { headers: memberHeaders })).status()).toBe(404)
      expect((await member.request.delete(discard, { headers: memberHeaders })).status()).toBe(204)
      expect((await owner.request.get(path, { headers: ownerHeaders })).status()).toBe(200)
      const text = 'Короткое видео в чате'
      await owner.getByRole('textbox', { name: 'Сообщение', exact: true }).fill(text)
      await owner.getByRole('button', { name: 'Отправить', exact: true }).click()
      const row = member.getByRole('log').getByRole('article').filter({ hasText: text })
      await row.getByRole('button', { name: 'Воспроизвести видео', exact: true }).click()
      await expect(row.locator('video')).toHaveJSProperty('videoWidth', 16)
      const partial = await member.request.get(path, {
        headers: { ...memberHeaders, Range: 'bytes=0-15' },
      })
      expect(partial.status()).toBe(206)
      expect(await partial.body()).toEqual(videoFile(1).buffer.subarray(0, 16))
      expect((await member.request.get(path)).status()).toBe(401)
      expect((await owner.request.delete(discard, { headers: ownerHeaders })).status()).toBe(204)
      expect((await member.request.get(path, { headers: memberHeaders })).status()).toBe(200)
      const pending = await owner.request.post('/api/v1/videos', {
        headers: ownerHeaders,
        multipart: { file: videoFile(2) },
      })
      expect(pending.status()).toBe(201)
      const pendingId: string = (await pending.json()).video_id
      const discarded = await owner.request.delete('/api/v1/videos/uploads/' + pendingId, {
        headers: ownerHeaders,
      })
      expect(discarded.status()).toBe(204)
      const rejected = await owner.request.post('/api/v1/chat/messages', {
        headers: ownerHeaders,
        data: { id: randomUUID(), attachments: [{ type: 'video', id: pendingId }] },
      })
      expect(rejected.status()).toBe(404)
      expect(await rejected.json()).toMatchObject({ unavailable_video_id: pendingId })
      await owner.getByRole('button', { name: 'Отправить', exact: true }).blur()
    })

    await owner.getByRole('button', { name: 'Профиль', exact: true }).click()
    await expect(owner.getByRole('button', { name: 'Удалённые записи', exact: true })).toHaveCount(
      0,
    )
  } finally {
    await memberContext.close()
  }
})
