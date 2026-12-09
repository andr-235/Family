import type { Account } from '../../api/auth'
import { Avatar } from '../../components/Avatar'
import { Button } from '../../components/Button'
import { useHouseholdProfiles } from '../../hooks/useHouseholdProfiles'
import { ProfileInvitation } from '../invitations/ProfileInvitation'
import '../invitations/Invitations.css'

export function ProfileFamily({
  account,
  token,
  busy,
}: {
  account: Account
  token: string
  busy: boolean
}) {
  const household = useHouseholdProfiles()
  const partner = household?.profiles.find(({ id }) => id !== account.id)

  return (
    <section className="profile-family" aria-labelledby="profile-family-title">
      <h2 id="profile-family-title">Семья</h2>
      {partner ? (
        <div className="profile-family-member">
          <Avatar src={household?.avatarFor(partner.avatar_revision)} />
          <div>
            <strong>{partner.display_name}</strong>
            <p>{account.role === 'owner' ? 'Участник семьи' : 'Владелец'}</p>
          </div>
        </div>
      ) : household?.status === 'error' ? (
        <>
          <p role="status">Не удалось загрузить состав семьи.</p>
          <Button
            variant="plain"
            className="family-profile-link profile-family-action"
            disabled={busy}
            onClick={() => void household.refresh()}
          >
            Повторить
          </Button>
        </>
      ) : household?.status !== 'ready' ? (
        <p role="status">Загружаем состав семьи…</p>
      ) : account.role === 'owner' ? (
        <>
          <p>Второй участник ещё не присоединился.</p>
          <ProfileInvitation
            token={token}
            disabled={busy}
            onAlreadyJoined={() => void household.refresh()}
          />
        </>
      ) : (
        <p>Других участников пока нет.</p>
      )}
    </section>
  )
}
