import { useState } from 'react'
import type { Account } from '../api/auth'
import { Avatar } from '../components/Avatar'
import { Button } from '../components/Button'
import { ZipDownloadButton } from '../components/ZipDownloadButton'
import { PageHeader } from '../components/PageHeader'

import { useHouseholdProfiles } from '../hooks/useHouseholdProfiles'
import { EditProfileDialog } from './EditProfileDialog'
import { ProfileInvitation } from './ProfileInvitation'

type Props = { account: Account; token: string; busy: boolean; onLogout: () => void; onSecurity: () => void; onStorage: () => void; onMemories: () => void; onWhatsNew: () => void; onFavorites: () => void; onDeleted: () => void; onArchive: () => void; onAlbums: () => void }

export function Profile({ account, token, busy, onLogout, onSecurity, onStorage, onMemories, onWhatsNew, onFavorites, onDeleted, onArchive, onAlbums }: Props) {
  const household = useHouseholdProfiles()
  const profile = household?.profiles.find((item) => item.id === account.id)
  const avatar = household?.avatarFor(profile?.avatar_revision)
  const [editing, setEditing] = useState(false)

  return (
    <main>
      <PageHeader title="Профиль" />
      <section className="family-profile" aria-label="Аккаунт">
        <div className="profile-identity">
          <Avatar src={avatar} size={26} />
          <div>
            <h2>{profile?.display_name ?? account.login}</h2>
            <p>{account.role === 'owner' ? 'Владелец' : 'Участник семьи'}</p>
          </div>
        </div>
        {editing && household && <EditProfileDialog token={token} login={account.login}
          name={profile?.display_name ?? account.login} hasAvatar={Boolean(profile?.avatar_revision)}
          avatar={avatar} refresh={household.refresh} onClose={() => setEditing(false)} />}
        <div className="family-profile-actions">
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={() => setEditing(true)}>Редактировать профиль</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onArchive}>Фотоархив</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onAlbums}>Альбомы</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onWhatsNew}>Что нового</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onMemories}>В этот день</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onFavorites}>Избранное</Button>
          {account.role === 'owner' && <ProfileInvitation token={token} disabled={busy} />}
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onDeleted}>Удалённые записи</Button>
          {account.role === 'owner' && <ZipDownloadButton token={token} disabled={busy} />}
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onStorage}>Место в хранилище</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onSecurity}>Безопасность</Button>
          <Button variant="plain" className="family-profile-link" disabled={busy} onClick={onLogout}>{busy ? 'Выходим…' : 'Выйти'}</Button>
        </div>
      </section>
    </main>
  )
}
