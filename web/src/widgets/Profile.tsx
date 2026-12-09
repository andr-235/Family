import {
  Bell, Bookmark, CalendarDays, ChevronRight, Download, FolderOpen, HardDrive,
  Images, LogOut, Pencil, ShieldCheck, Trash2,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useId, useState } from 'react'
import type { Account } from '../api/auth'
import { Avatar } from '../components/Avatar'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { ZipDownloadButton } from '../components/ZipDownloadButton'
import { useHouseholdProfiles } from '../hooks/useHouseholdProfiles'
import { useStorageUsage } from '../hooks/useStorageUsage'
import { formatBytes } from '../storage/formatBytes'
import { EditProfileDialog } from './EditProfileDialog'
import { ProfileFamily } from './ProfileFamily'
import './Profile.css'

type Props = {
  account: Account
  token: string
  busy: boolean
  onLogout: () => void
  onSecurity: () => void
  onStorage: () => void
  onMemories: () => void
  onWhatsNew: () => void
  onFavorites: () => void
  onDeleted: () => void
  onArchive: () => void
  onAlbums: () => void
}

type RowProps = {
  icon: LucideIcon
  label: string
  hint?: string
  busy: boolean
  onClick: () => void
  variant?: 'new' | 'logout'
}

function ProfileRow({ icon: Icon, label, hint, busy, onClick, variant }: RowProps) {
  const hintId = useId()
  return (
    <Button variant="plain" className={variant ? `profile-row profile-row--${variant}` : 'profile-row'}
      aria-label={label} aria-describedby={hint ? hintId : undefined} disabled={busy} onClick={onClick}>
      <Icon className="profile-row-icon" size={20} aria-hidden="true" />
      <span className="profile-row-label">
        {label}
        {hint && <small id={hintId}>{hint}</small>}
      </span>
      {variant !== 'logout' && <ChevronRight className="profile-row-arrow" size={18} aria-hidden="true" />}
    </Button>
  )
}

export function Profile({ account, token, busy, onLogout, onSecurity, onStorage, onMemories, onWhatsNew, onFavorites, onDeleted, onArchive, onAlbums }: Props) {
  const household = useHouseholdProfiles()
  const profile = household?.profiles.find((item) => item.id === account.id)
  const avatar = household?.avatarFor(profile?.avatar_revision)
  const name = profile?.display_name ?? account.login
  const { result } = useStorageUsage(token)
  const storageHint = result?.usage ? formatBytes(result.usage.total_bytes) : undefined
  const [editing, setEditing] = useState(false)

  return (
    <main className="profile-page">
      <PageHeader title="Профиль" />

      <section className="profile-heading" aria-label="Аккаунт">
        <Avatar src={avatar} size={29} />
        <div className="profile-heading-info">
          <h2>{name}</h2>
          <p><span>@{account.login}</span> <span aria-hidden="true">·</span> {account.role === 'owner' ? 'Владелец' : 'Участник семьи'}</p>
          <Button variant="plain" className="profile-edit" disabled={busy || !household} onClick={() => setEditing(true)}>
            <Pencil size={14} aria-hidden="true" /> Редактировать
          </Button>
        </div>
      </section>
      {editing && household && <EditProfileDialog token={token} login={account.login}
        name={name} hasAvatar={Boolean(profile?.avatar_revision)}
        avatar={avatar} refresh={household.refresh} onClose={() => setEditing(false)} />}

      <ProfileRow icon={Bell} label="Что нового" hint="Записи и комментарии" variant="new" busy={busy} onClick={onWhatsNew} />
      <ProfileFamily account={account} token={token} busy={busy} />

      <section className="profile-group" aria-labelledby="profile-memories">
        <h2 id="profile-memories">Воспоминания</h2>
        <div className="profile-group-rows">
          <ProfileRow icon={Images} label="Фотоархив" busy={busy} onClick={onArchive} />
          <ProfileRow icon={FolderOpen} label="Альбомы" busy={busy} onClick={onAlbums} />
          <ProfileRow icon={Bookmark} label="Избранное" busy={busy} onClick={onFavorites} />
          <ProfileRow icon={CalendarDays} label="В этот день" busy={busy} onClick={onMemories} />
        </div>
      </section>

      <section className="profile-group" aria-labelledby="profile-data">
        <h2 id="profile-data">Аккаунт и данные</h2>
        <div className="profile-group-rows">
          <ProfileRow icon={ShieldCheck} label="Безопасность" busy={busy} onClick={onSecurity} />
          <ProfileRow icon={HardDrive} label="Место в хранилище" hint={storageHint} busy={busy} onClick={onStorage} />
          <ProfileRow icon={Trash2} label="Удалённые записи" busy={busy} onClick={onDeleted} />
          {account.role === 'owner' && <ZipDownloadButton token={token} disabled={busy} label="Экспорт семьи"
            icon={<Download className="profile-row-icon" size={20} aria-hidden="true" />} className="profile-row" />}
        </div>
      </section>

      <ProfileRow icon={LogOut} label={busy ? 'Выходим…' : 'Выйти'} variant="logout" busy={busy} onClick={onLogout} />
    </main>
  )
}
