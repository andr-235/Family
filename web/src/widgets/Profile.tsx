import type { Account } from '../api/auth'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'

type Props = { account: Account; busy: boolean; onLogout: () => void; onDeleted: () => void }

export function Profile({ account, busy, onLogout, onDeleted }: Props) {
  return (
    <main>
      <PageHeader title="Профиль" />
      <section className="family-profile" aria-label="Аккаунт">
        <h2>{account.login}</h2>
        <p>{account.role === 'owner' ? 'Владелец' : 'Участник семьи'}</p>
        <div className="family-profile-actions">
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onDeleted}>Удалённые записи</Button>
          <Button disabled={busy} onClick={onLogout}>{busy ? 'Выходим…' : 'Выйти'}</Button>
        </div>
      </section>
    </main>
  )
}
