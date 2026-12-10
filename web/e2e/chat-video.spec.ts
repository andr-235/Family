import { expect, test, type Page } from '@playwright/test'
import { message, owner, photoFile, setup, video } from './chat-fixture'
import { videoFile } from './video-fixture'

const pick = (page: Page) => page.getByLabel('Добавить видео', { exact: true })
const send = (page: Page) => page.getByRole('button', { name: 'Отправить', exact: true })

test('видео загружается сразу, повторяется вручную и хранится при переходе в ленту', async ({
  page,
}) => {
  const { tab, log, uploads, planUpload, sentAttachments, sendIds, loseSendResponse } =
    await setup(page)
  let release!: () => void
  const pause = new Promise<number>((resolve) => {
    release = () => resolve(503)
  })
  planUpload('video-1.webm', () => pause)
  await pick(page).setInputFiles(videoFile(1), { timeout: 3500 })
  try {
    await expect.poll(() => uploads).toEqual(['video-1.webm'])
    await expect(page.getByRole('progressbar', { name: /video-1/ })).toBeVisible()
    await expect(send(page)).toBeDisabled()
    await expect(page.getByLabel('Добавить фото', { exact: true })).toBeDisabled()
    await page.getByRole('button', { name: 'Лента', exact: true }).click()
    await tab.click()
    await expect(page.getByText('video-1.webm', { exact: true })).toBeVisible()
  } finally {
    release()
  }
  await page.getByRole('button', { name: /Повторить загрузку.*video-1/ }).click()
  loseSendResponse()
  await send(page).click()
  await page.getByRole('button', { name: 'Повторить отправку', exact: true }).click()
  await expect(log.getByRole('button', { name: 'Воспроизвести видео', exact: true })).toHaveCount(1)
  expect(uploads).toEqual(['video-1.webm', 'video-1.webm'])
  expect(sendIds[0]).toBe(sendIds[1])
  expect(sentAttachments).toEqual([
    [{ type: 'video', id: video(1).id }],
    [{ type: 'video', id: video(1).id }],
  ])
})

test('видео в чате не скачивается до нажатия и воспроизводится в сообщении', async ({ page }) => {
  const { log, videoReads } = await setup(page, 40, 0, [message(40, 'Наш клип', owner, [video(2)])])
  const row = log.getByRole('article').filter({ hasText: 'Наш клип' })
  const play = row.getByRole('button', { name: 'Воспроизвести видео', exact: true })
  await expect(play).toBeVisible({ timeout: 3500 })
  expect(videoReads).toEqual([])
  await play.click()
  const player = row.locator('video')
  await expect(player).toHaveJSProperty('videoWidth', 16)
  await expect
    .poll(() => player.evaluate((element) => (element as HTMLVideoElement).currentTime))
    .toBeGreaterThan(0)
  expect(videoReads).toEqual([video(2).id])
})

test('правка заменяет видео только после успеха; фото и видео не смешиваются', async ({ page }) => {
  const { log, failEdit, savedAttachments } = await setup(page, 40, 0, [
    message(40, 'Прежний клип', owner, [video(3)]),
  ])
  const row = log.getByRole('article').filter({ hasText: 'Прежний клип' })
  await row.getByRole('button', { name: 'Действия с сообщением', exact: true }).click()
  await page.getByRole('button', { name: 'Изменить', exact: true }).click()
  await expect(page.getByLabel('Добавить фото', { exact: true })).toBeDisabled()
  await page
    .getByLabel('Заменить видео', { exact: true })
    .setInputFiles(videoFile(4), { timeout: 3500 })
  const save = page.getByRole('button', { name: 'Сохранить', exact: true })
  await expect(save).toBeEnabled()
  await page.getByRole('textbox', { name: 'Сообщение' }).fill('Новый клип')
  failEdit()
  await save.click()
  await expect(row).toBeVisible()
  await expect(page.getByRole('alert')).toBeVisible()
  await save.click()
  await expect(log.getByText('Новый клип', { exact: true })).toBeVisible()
  expect(savedAttachments).toEqual([
    [{ type: 'video', id: video(4).id }],
    [{ type: 'video', id: video(4).id }],
  ])
  await page.getByLabel('Добавить фото', { exact: true }).setInputFiles(photoFile(5))
  await expect(pick(page)).toBeDisabled()
})
