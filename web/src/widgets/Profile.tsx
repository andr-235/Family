import type { Account } from '../api/auth'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'

type Props = { account: Account; busy: boolean; onLogout: () => void }

export function Profile({ account, busy, onLogout }: Props) {
  return (
    <main>
      <PageHeader title="Профиль" />
      <section className="family-profile" aria-label="Аккаунт">
        <h2>{account.login}</h2>
        <p>{account.role === 'owner' ? 'Владелец' : 'Участник семьи'}</p>
        <Button disabled={busy} onClick={onLogout}>{busy ? 'Выходим…' : 'Выйти'}</Button>
      </section>
    </main>
  )
}
