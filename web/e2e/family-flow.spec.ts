import { devices, expect, test, type Page } from '@playwright/test'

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
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await expect(page.getByRole('navigation', { name: 'Основная навигация' })).toBeVisible()
}

function testPost(page: Page) {
  return page.getByRole('article', { name: 'Запись' }).filter({ hasText: caption })
}

async function expectPhoto(page: Page) {
  const photo = testPost(page).getByRole('img', { name: 'Фото 1 из 1' })
  await expect(photo).toBeVisible()
  await expect(photo).toHaveJSProperty('naturalWidth', 4)
}

test('two family accounts invite, publish a photo, delete and restore the post', async ({
  page: owner, browser, baseURL,
}) => {
  if (!baseURL || new URL(baseURL).hostname !== '127.0.0.1') {
    throw new Error('Set FAMILY_E2E_ORIGIN to an isolated loopback Compose test stack.')
  }

  await test.step('Owner signs in and requests an invitation', async () => {
    await owner.goto('/')
    await signIn(owner, 'e2e-owner')
    await owner.getByRole('button', { name: 'Профиль', exact: true }).click()
    await owner.getByRole('button', { name: 'Пригласить', exact: true }).click()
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
    await test.step('Invited member registers and signs in independently', async () => {
      await member.goto(invitation.href)
      await fillCredentials(member, 'e2e-member')
      await member.getByRole('button', { name: 'Создать аккаунт', exact: true }).click()
      await expect(member.getByRole('button', { name: 'Войти', exact: true })).toBeVisible()
      await signIn(member, 'e2e-member')
    })

    await test.step('Owner publishes a photo visible to both family members', async () => {
      await owner.getByRole('button', { name: 'Новая запись', exact: true }).click()
      await owner.getByLabel('Текст или подпись к фото').fill(caption)
      await owner.getByLabel('Добавить фото').setInputFiles({
        name: 'synthetic.png', mimeType: 'image/png', buffer: png,
      })
      await owner.getByRole('button', { name: 'Опубликовать', exact: true }).click()
      await expectPhoto(owner)
      await member.reload()
      await signIn(member, 'e2e-member')
      await expectPhoto(member)
    })

    await test.step('The member can find the post and view storage usage', async () => {
      await member.getByRole('button', { name: 'Поиск по записям' }).click()
      await member.getByRole('searchbox', { name: 'Слова в записи' }).fill('Синтетическое')
      await member.getByRole('button', { name: 'Найти', exact: true }).click()
      await member.getByRole('button', { name: new RegExp(caption) }).click()
      await expectPhoto(member)
      await member.getByRole('button', { name: 'Назад к поиску' }).click()
      await expect(member.getByRole('searchbox', { name: 'Слова в записи' }))
        .toHaveValue('Синтетическое')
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
      await owner.getByRole('dialog', { name: 'Удалить запись?' })
        .getByRole('button', { name: 'Удалить запись', exact: true }).click()
      await expect(testPost(owner)).toHaveCount(0)
      await member.reload()
      await signIn(member, 'e2e-member')
      await expect(member.getByText('Пока нет записей. Здесь будут ваши семейные фото и истории.', { exact: true })).toBeVisible()
      await expect(testPost(member)).toHaveCount(0)
    })

    await test.step('The owner restores the post and both can see the photo again', async () => {
      await owner.getByRole('button', { name: 'Профиль', exact: true }).click()
      await owner.getByRole('button', { name: 'Удалённые записи', exact: true }).click()
      const deleted = owner.getByRole('listitem').filter({ hasText: caption })
      await deleted.getByRole('button', { name: 'Восстановить', exact: true }).click()
      await expect(owner.getByText('Пока нет записей, которые можно восстановить.')).toBeVisible()
      await owner.getByRole('button', { name: 'Назад в профиль', exact: true }).click()
      await owner.getByRole('button', { name: 'Лента', exact: true }).click()
      await expectPhoto(owner)
      await member.reload()
      await signIn(member, 'e2e-member')
      await expectPhoto(member)
    })
  } finally {
    await memberContext.close()
  }
})
