import type { Account } from '../api/auth'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'

import { ProfileInvitation } from './ProfileInvitation'

type Props = { account: Account; token: string; busy: boolean; onLogout: () => void; onMemories: () => void; onFavorites: () => void; onDeleted: () => void; onArchive: () => void; onAlbums: () => void }

export function Profile({ account, token, busy, onLogout, onMemories, onFavorites, onDeleted, onArchive, onAlbums }: Props) {
  return (
    <main>
      <PageHeader title="Профиль" />
      <section className="family-profile" aria-label="Аккаунт">
        <h2>{account.login}</h2>
        <p>{account.role === 'owner' ? 'Владелец' : 'Участник семьи'}</p>
        <div className="family-profile-actions">
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onArchive}>Фотоархив</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onAlbums}>Альбомы</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onMemories}>В этот день</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onFavorites}>Избранное</Button>
          {account.role === 'owner' && <ProfileInvitation token={token} disabled={busy} />}
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onDeleted}>Удалённые записи</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onLogout}>{busy ? 'Выходим…' : 'Выйти'}</Button>
        </div>
      </section>
    </main>
  )
}
