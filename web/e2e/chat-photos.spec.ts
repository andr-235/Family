import { expect, test, type Page } from '@playwright/test'
import { message, owner, photo, photoFile, setup } from './chat-fixture'

const composer = (page: Page) => page.locator('form.chat-composer')
const input = (page: Page) => page.getByLabel('Добавить фото', { exact: true })
const send = (page: Page) => page.getByRole('button', { name: 'Отправить', exact: true })
const ref = (index: number) => ({ type: 'photo', id: photo(index).id })

test('фото загружается сразу; сбой повторяется только для одного файла', async ({ page }) => {
  const { planUpload, uploads, sendIds } = await setup(page)
  let release!: () => void
  const pause = new Promise<number>((resolve) => {
    release = () => resolve(201)
  })
  planUpload('photo-1.jpg', () => pause)
  await input(page).setInputFiles(photoFile(1), { timeout: 3500 })
  try {
    await expect.poll(() => uploads).toEqual(['photo-1.jpg'])
    await expect(composer(page).getByRole('progressbar', { name: /photo-1\.jpg/ })).toBeVisible()
    await composer(page).getByRole('textbox').fill('Подпись пока фото загружается')
    await expect(send(page)).toBeDisabled()
    expect(sendIds).toEqual([])
  } finally {
    release()
  }

  planUpload('photo-2.jpg', async () => 503)
  await input(page).setInputFiles(photoFile(2))
  const retry = composer(page).getByRole('button', { name: /Повторить загрузку.*photo-2\.jpg/ })
  await expect(retry).toBeVisible()
  expect(uploads).toEqual(['photo-1.jpg', 'photo-2.jpg'])
  await retry.click()
  await expect(send(page)).toBeEnabled()
  expect(uploads).toEqual(['photo-1.jpg', 'photo-2.jpg', 'photo-2.jpg'])
  expect(sendIds).toEqual([])
})

test('группа фото без подписи отправляется одним сообщением даже после потери ответа', async ({
  page,
}) => {
  const { log, uploads, sendIds, sentAttachments, loseSendResponse } = await setup(page)
  await input(page).setInputFiles([photoFile(1), photoFile(2)], { timeout: 3500 })
  await expect(send(page)).toBeEnabled()
  loseSendResponse()
  await send(page).click()
  await page.getByRole('button', { name: 'Повторить отправку', exact: true }).click()
  const first = log.getByRole('button', { name: 'Открыть фото 1 из 2', exact: true })
  const group = log.getByRole('article').filter({
    has: page.getByRole('button', { name: 'Открыть фото 1 из 2', exact: true }),
  })
  await expect(first).toHaveCount(1)
  await expect(
    group.getByRole('button', { name: 'Открыть фото 2 из 2', exact: true }),
  ).toBeVisible()
  expect(sendIds).toHaveLength(2)
  expect(sendIds[0]).toBe(sendIds[1])
  expect(sentAttachments).toEqual([
    [ref(1), ref(2)],
    [ref(1), ref(2)],
  ])
  expect([...uploads].sort()).toEqual(['photo-1.jpg', 'photo-2.jpg'])
})

test('фото, подпись и незавершённая загрузка сохраняются при переходе в ленту', async ({
  page,
}) => {
  const { tab, uploads, planUpload, sendIds } = await setup(page)
  let release!: () => void
  const pause = new Promise<number>((resolve) => {
    release = () => resolve(201)
  })
  planUpload('photo-3.jpg', () => pause)
  const caption = composer(page).getByRole('textbox')
  await input(page).setInputFiles(photoFile(3), { timeout: 3500 })
  try {
    await expect.poll(() => uploads).toEqual(['photo-3.jpg'])
    await caption.fill('Фото пока в черновике')
    await caption.blur()
    await page.getByRole('button', { name: 'Лента', exact: true }).click()
    await tab.click()
    await expect(caption).toHaveValue('Фото пока в черновике')
    await expect(composer(page).getByRole('progressbar', { name: /photo-3\.jpg/ })).toBeVisible()
    await expect(send(page)).toBeDisabled()
    expect(sendIds).toEqual([])
  } finally {
    release()
  }
  await expect(send(page)).toBeEnabled()
  expect(uploads).toEqual(['photo-3.jpg'])

  await page.reload()
  await page.getByLabel('Логин', { exact: true }).fill('owner')
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await tab.click()
  await expect(caption).toHaveValue('')
  await expect(composer(page).getByRole('button', { name: /Убрать фото/ })).toHaveCount(0)
})

test('группа из шести фото показывает четыре плитки и листается в полноэкранном просмотре', async ({
  page,
}) => {
  const media = Array.from({ length: 6 }, (_, index) => photo(index + 1))
  const { log } = await setup(page, 40, 0, [message(40, 'Фотографии поездки', owner, media)])
  const album = log.getByRole('article').filter({ hasText: 'Фотографии поездки' })
  const tile = album.getByRole('button', { name: 'Открыть фото 4 из 6', exact: true })
  await expect(tile).toBeVisible({ timeout: 3500 })
  await expect(album.getByRole('button', { name: /^Открыть фото \d+ из 6/u })).toHaveCount(4)
  await expect(tile.getByText('+2', { exact: true })).toBeVisible()
  await tile.click()
  const viewer = page.getByRole('dialog', { name: 'Полноэкранный просмотр фото' })
  const fourth = viewer.getByRole('img', { name: 'Фото 4 из 6', exact: true })
  await expect(fourth).toHaveJSProperty('naturalWidth', 4)
  const touch = { pointerType: 'touch', isPrimary: true, pointerId: 1 }
  await fourth.dispatchEvent('pointerdown', { ...touch, clientX: 180 })
  await fourth.dispatchEvent('pointerup', { ...touch, clientX: 60 })
  await expect(viewer.getByRole('img', { name: 'Фото 5 из 6', exact: true })).toBeVisible()
})

test('ошибка правки не меняет опубликованные фото, повтор сохраняет замену', async ({ page }) => {
  const { log, savedAttachments, uploads, failEdit } = await setup(page, 40, 0, [
    message(40, 'Фото до правки', owner, [photo(7, 1), photo(8, 2)]),
  ])
  const original = log.getByRole('article').filter({ hasText: 'Фото до правки' })
  await original.getByRole('button', { name: 'Действия с сообщением', exact: true }).click()
  await page.getByRole('button', { name: 'Изменить', exact: true }).click()
  await expect(
    composer(page).getByRole('button', { name: 'Убрать фото 1', exact: true }),
  ).toBeVisible({ timeout: 3500 })
  await composer(page).getByRole('button', { name: 'Убрать фото 1', exact: true }).click()
  await input(page).setInputFiles(photoFile(9))
  const save = page.getByRole('button', { name: 'Сохранить', exact: true })
  await expect(save).toBeEnabled()
  const caption = composer(page).getByRole('textbox')
  await caption.fill('Фото после правки')
  failEdit()
  await save.click()
  await expect(composer(page).getByRole('alert')).toBeVisible()
  await expect(original.getByRole('button', { name: /^Открыть фото \d+ из 2/u })).toHaveCount(2)
  await expect(caption).toHaveValue('Фото после правки')
  await save.click()
  await expect(log.getByText('Фото после правки', { exact: true })).toBeVisible()
  await expect(original).toHaveCount(0)
  expect(savedAttachments).toEqual([
    [ref(8), ref(9)],
    [ref(8), ref(9)],
  ])
  expect(uploads).toEqual(['photo-9.jpg'])
})

test('недоступное фото можно перезагрузить отдельно, не потеряв подпись', async ({ page }) => {
  const { log, uploads } = await setup(page)
  let reject = true
  await page.route('**/api/v1/chat/messages', async (route) => {
    if (!reject || route.request().method() !== 'POST') return route.fallback()
    reject = false
    return route.fulfill({
      status: 404,
      json: { detail: 'Загруженное фото недоступно.', unavailable_photo_ids: [photo(2).id] },
    })
  })
  await input(page).setInputFiles([photoFile(1), photoFile(2)])
  const caption = composer(page).getByRole('textbox')
  await caption.fill('Подпись сохранена')
  await send(page).click()
  await expect(caption).toHaveValue('Подпись сохранена')
  await composer(page)
    .getByRole('button', { name: /Повторить загрузку.*photo-2/ })
    .click({ timeout: 3500 })
  await send(page).click()
  await expect(log.getByText('Подпись сохранена', { exact: true })).toBeVisible()
  expect([...uploads].sort()).toEqual(['photo-1.jpg', 'photo-2.jpg', 'photo-2.jpg'])
})

test('удаление фото из черновика отменяет загрузку на сервере', async ({ page }) => {
  await setup(page)
  const discarded: string[] = []
  await page.route('**/api/v1/photos/uploads/*', async (route) => {
    if (route.request().method() !== 'DELETE') return route.fallback()
    discarded.push(route.request().url().split('/').at(-1) ?? '')
    return route.fulfill({ status: 204 })
  })
  await input(page).setInputFiles(photoFile(5))
  await expect(send(page)).toBeEnabled()
  await composer(page).getByRole('button', { name: 'Убрать фото 1' }).click()
  await expect.poll(() => discarded, { timeout: 3500 }).toEqual([photo(5).id])
  await expect(send(page)).toBeDisabled()
})

test('убранное во время загрузки фото отменяется после ответа сервера', async ({ page }) => {
  const { planUpload, uploads } = await setup(page)
  let complete!: (status: number) => void
  const pause = new Promise<number>((resolve) => {
    complete = resolve
  })
  planUpload('photo-6.jpg', () => pause)
  const discarded: string[] = []
  await page.route('**/api/v1/photos/uploads/*', async (route) => {
    if (route.request().method() !== 'DELETE') return route.fallback()
    discarded.push(route.request().url().split('/').at(-1) ?? '')
    return route.fulfill({ status: 204 })
  })
  await input(page).setInputFiles(photoFile(6))
  try {
    await expect.poll(() => uploads).toEqual(['photo-6.jpg'])
    await composer(page).getByRole('button', { name: 'Убрать фото 1' }).click()
  } finally {
    complete(201)
  }
  await expect.poll(() => discarded).toEqual([photo(6).id])
  await expect(send(page)).toBeDisabled()
})

test('правка только подписи не отправляет старый список фото', async ({ page }) => {
  const { log } = await setup(page, 40, 0, [message(40, 'До правки', owner, [photo(7)])])
  const payloads: { attachments?: unknown }[] = []
  await page.route('**/api/v1/chat/messages/*', async (route) => {
    if (route.request().method() === 'PATCH') payloads.push(route.request().postDataJSON())
    return route.fallback()
  })
  await log
    .getByRole('article')
    .filter({ hasText: 'До правки' })
    .getByRole('button', { name: 'Действия с сообщением', exact: true })
    .click()
  await page.getByRole('button', { name: 'Изменить', exact: true }).click()
  await composer(page).getByRole('textbox').fill('Новая подпись')
  await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
  await expect(log.getByText('Новая подпись', { exact: true })).toBeVisible()
  expect(payloads).toEqual([{ text: 'Новая подпись' }])
})
