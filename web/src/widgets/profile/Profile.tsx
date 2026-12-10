import {
  Bookmark,
  CalendarDays,
  Download,
  FolderOpen,
  HardDrive,
  Images,
  LogOut,
  Pencil,
  ShieldCheck,
} from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../../api/auth'
import type { useChatPush } from '../../hooks/useChatPush'
import { Avatar } from '../../components/Avatar'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { useHouseholdProfiles } from '../../hooks/useHouseholdProfiles'
import { useZipDownload } from '../../hooks/useZipDownload'
import { useStorageUsage } from '../../hooks/useStorageUsage'
import { formatBytes } from '../../storage/formatBytes'
import { ChatPushSetting } from './ChatPushSetting'
import { EditProfileDialog } from './EditProfileDialog'
import { ProfileFamily } from './ProfileFamily'
import { ProfileRow } from './ProfileRow'
import './Profile.css'

type Props = {
  account: Account
  token: string
  busy: boolean
  push: ReturnType<typeof useChatPush>
  onLogout: () => void
  onSecurity: () => void
  onStorage: () => void
  onMemories: () => void
  onFavorites: () => void
  onArchive: () => void
  onAlbums: () => void
}

export function Profile({
  account,
  token,
  busy,
  push,
  onLogout,
  onSecurity,
  onStorage,
  onMemories,
  onFavorites,
  onArchive,
  onAlbums,
}: Props) {
  const household = useHouseholdProfiles()
  const profile = household?.profiles.find((item) => item.id === account.id)
  const avatar = household?.avatarFor(profile?.avatar_revision)
  const name = profile?.display_name ?? account.login
  const { result } = useStorageUsage(token)
  const { downloadFamily, downloading } = useZipDownload()
  const storageHint = result?.usage ? formatBytes(result.usage.total_bytes) : undefined
  const [editing, setEditing] = useState(false)
  const memories = [
    { icon: Images, label: 'Фотоархив', onClick: onArchive },
    { icon: FolderOpen, label: 'Альбомы', onClick: onAlbums },
    { icon: Bookmark, label: 'Избранное', onClick: onFavorites },
    { icon: CalendarDays, label: 'В этот день', onClick: onMemories },
  ]
  const accountRows = [
    { icon: ShieldCheck, label: 'Безопасность', onClick: onSecurity },
    { icon: HardDrive, label: 'Место в хранилище', hint: storageHint, onClick: onStorage },
  ]

  return (
    <main className="profile-page">
      <PageHeader title="Профиль" />

      <section className="profile-heading" aria-label="Аккаунт">
        <Avatar src={avatar} size={29} />
        <div className="profile-heading-info">
          <h2>{name}</h2>
          <p>
            <span>@{account.login}</span> <span aria-hidden="true">·</span>{' '}
            {account.role === 'owner' ? 'Владелец' : 'Участник семьи'}
          </p>
          <Button
            variant="plain"
            className="profile-edit"
            disabled={busy || !household}
            onClick={() => setEditing(true)}
          >
            <Pencil size={14} aria-hidden="true" /> Редактировать
          </Button>
        </div>
      </section>
      {editing && household && (
        <EditProfileDialog
          token={token}
          login={account.login}
          name={name}
          hasAvatar={Boolean(profile?.avatar_revision)}
          avatar={avatar}
          refresh={household.refresh}
          onClose={() => setEditing(false)}
        />
      )}

      <ProfileFamily account={account} token={token} busy={busy} />

      <section className="profile-group" aria-labelledby="profile-memories">
        <h2 id="profile-memories">Воспоминания</h2>
        <div className="profile-group-rows">
          {memories.map((row) => (
            <ProfileRow key={row.label} {...row} busy={busy} />
          ))}
        </div>
      </section>

      <section className="profile-group" aria-labelledby="profile-data">
        <h2 id="profile-data">Аккаунт и данные</h2>
        <div className="profile-group-rows">
          {accountRows.map((row) => (
            <ProfileRow key={row.label} {...row} busy={busy} />
          ))}
          <ChatPushSetting push={push} />
          {account.role === 'owner' && (
            <Button
              variant="plain"
              className="profile-row"
              aria-busy={downloading}
              disabled={busy || downloading}
              onClick={() => void downloadFamily(token)}
            >
              <Download className="profile-row-icon" size={20} aria-hidden="true" />
              <span>{downloading ? 'Готовим ZIP…' : 'Экспорт семьи'}</span>
            </Button>
          )}
        </div>
      </section>

      <ProfileRow
        icon={LogOut}
        label={busy ? 'Выходим…' : 'Выйти'}
        variant="logout"
        busy={busy}
        onClick={onLogout}
      />
    </main>
  )
}
