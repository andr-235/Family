import { expect, test, type Page } from '@playwright/test'

const id = {
  owner: '11111111-1111-4111-8111-111111111111',
  member: '22222222-2222-4222-8222-222222222222',
}
const names = { owner: 'Светлана', member: 'Николай' }
const jpeg = Buffer.from(
  '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAEAAQDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAb/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAABgf/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCLAGVxf//Z',
  'base64',
)
const expires = '2099-12-09T14:35:00Z'
const invitationExpires = new Date(Date.now() + 3_600_000).toISOString()

async function openProfile(page: Page, role: 'owner' | 'member', joined: boolean) {
  let storageRequests = 0
  let avatarRequests = 0
  let displayName = names[role]
  let releaseProfiles: () => void = () => {}
  const allowProfiles = new Promise<void>((resolve) => {
    releaseProfiles = resolve
  })
  await page.setViewportSize({ width: 320, height: 720 })
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        writeText: async (value: string) => {
          document.documentElement.dataset.mockClipboard = value
        },
      },
    })
  })
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname
    if (path === '/api/v1/auth/login') {
      return route.fulfill({
        json: { access_token: 'fixture-only', token_type: 'bearer', expires_at: expires },
      })
    }
    if (path === '/api/v1/me') {
      return route.fulfill({
        json: { id: id[role], login: `test-${role}`, role, created_at: expires },
      })
    }
    if (path === '/api/v1/profiles') {
      await allowProfiles
      const roles = joined ? (['owner', 'member'] as const) : (['owner'] as const)
      return route.fulfill({
        json: roles.map((item) => ({
          id: id[item],
          display_name: item === role ? displayName : names[item],
          avatar_revision: id[item],
        })),
      })
    }
    if (path === '/api/v1/me/profile' && route.request().method() === 'PATCH') {
      displayName = route.request().postDataJSON().display_name
      return route.fulfill({ status: 204 })
    }
    if (path.startsWith('/api/v1/profiles/') && path.includes('/avatar/')) {
      avatarRequests++
      return route.fulfill({ contentType: 'image/jpeg', body: jpeg })
    }
    if (path === '/api/v1/posts') {
      return route.fulfill({ json: { items: [], limit: 20, next_cursor: null } })
    }
    if (path === '/api/v1/me/storage/usage') {
      storageRequests++
      return route.fulfill({
        json: {
          total_bytes: 175 * 1024 ** 2,
          photos_bytes: 175 * 1024 ** 2,
          videos_bytes: 0,
          pending_cleanup_bytes: 0,
        },
      })
    }
    if (path === '/api/v1/invitations' && role === 'owner' && !joined) {
      return route.fulfill({
        status: 201,
        json: {
          invite_url: url.origin + '/invite#token=fixture-only',
          expires_at: invitationExpires,
        },
      })
    }
    return route.fulfill({ status: 404, json: { detail: 'Mock route unavailable' } })
  })
  await page.goto('/')
  await page.getByLabel('Логин', { exact: true }).fill('test-' + role)
  await page.getByLabel('Пароль', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await page.getByRole('button', { name: 'Профиль', exact: true }).click()
  return { releaseProfiles, requestCount: () => storageRequests, avatarCount: () => avatarRequests }
}

test('profile waits for member status and shows a compact invitation to its owner', async ({
  page,
}) => {
  await page.clock.install()
  const { releaseProfiles, requestCount } = await openProfile(page, 'owner', false)
  const invite = page.getByRole('button', { name: 'Пригласить', exact: true })
  await expect(invite).not.toBeVisible()
  releaseProfiles()
  await expect(page.getByText(names.owner, { exact: true })).toBeVisible()
  await expect(page.getByText(/@test-owner/)).toBeVisible()
  await expect(page.getByText('Воспоминания', { exact: true })).toBeVisible()
  await expect(page.getByText('Аккаунт и данные', { exact: true })).toBeVisible()
  await expect(page.getByText(/175\s*МиБ/)).toBeVisible()
  expect(requestCount()).toBe(1)
  await invite.click()

  const link = page.getByLabel('Ссылка-приглашение', { exact: true })
  await expect(link).not.toBeVisible()
  await expect(page.locator('time[datetime="' + invitationExpires + '"]')).toBeVisible()
  await page.getByRole('button', { name: 'Скопировать ссылку', exact: true }).click()
  await expect(page.locator('html')).toHaveAttribute('data-mock-clipboard', /#token=fixture-only$/)
  await page.getByText('Показать ссылку', { exact: true }).click()
  await expect(link).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.clock.fastForward(3_601_000)
  await expect(invite).toBeVisible()
  await expect(link).toHaveCount(0)
})

for (const role of ['owner', 'member'] as const) {
  test(`joined ${role} sees the other person instead of a new invite`, async ({ page }) => {
    const { releaseProfiles } = await openProfile(page, role, true)
    releaseProfiles()
    const family = page.getByRole('region', { name: 'Семья', exact: true })
    await expect(
      family.getByText(names[role === 'owner' ? 'member' : 'owner'], { exact: true }),
    ).toBeVisible()
    await expect(family.locator('img')).toHaveJSProperty('naturalWidth', 4)
    await expect(page.getByRole('button', { name: 'Пригласить', exact: true })).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Экспорт семьи', exact: true })).toHaveCount(
      role === 'owner' ? 1 : 0,
    )
  })
}

test('changing the display name keeps the same loaded avatars', async ({ page }) => {
  const { releaseProfiles, avatarCount } = await openProfile(page, 'owner', true)
  releaseProfiles()
  const mine = page.getByRole('region', { name: 'Аккаунт', exact: true })
  const partner = page.getByRole('region', { name: 'Семья', exact: true })
  await expect(mine.locator('img')).toHaveJSProperty('naturalWidth', 4)
  const ownerAvatar = await mine.locator('img').getAttribute('src')
  const memberAvatar = await partner.locator('img').getAttribute('src')
  expect(avatarCount()).toBe(2)

  await page.getByRole('button', { name: 'Редактировать', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Редактировать профиль' })
  await dialog.getByLabel('Имя для семьи').fill('Новое имя')
  await dialog.getByRole('button', { name: 'Сохранить имя' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(mine.getByRole('heading', { name: 'Новое имя' })).toBeVisible()
  await expect(mine.locator('img')).toHaveAttribute('src', ownerAvatar!)
  await expect(partner.locator('img')).toHaveAttribute('src', memberAvatar!)
  expect(avatarCount()).toBe(2)
})
