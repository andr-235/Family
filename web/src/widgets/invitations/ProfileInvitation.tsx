import { Button } from '../../components/Button'
import { Input } from '../../components/Input'
import { useIssueInvitation } from '../../hooks/useInvitations'
import './Invitations.css'

const expiry = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeStyle: 'medium' })

export function ProfileInvitation({
  token,
  disabled,
  onAlreadyJoined,
}: {
  token: string
  disabled: boolean
  onAlreadyJoined?: () => void
}) {
  const { invitation, error, copyStatus, busy, issue, copy } = useIssueInvitation(
    token,
    onAlreadyJoined,
  )

  return (
    <section className="profile-invitation" aria-label="Приглашение" aria-busy={busy}>
      {invitation ? (
        <>
          <p>
            Одноразовая ссылка до{' '}
            <time dateTime={invitation.expires_at}>
              {expiry.format(new Date(invitation.expires_at))}
            </time>
            .
          </p>
          <Button
            variant="plain"
            className="family-profile-link profile-family-action"
            disabled={disabled}
            onClick={() => void copy()}
          >
            Скопировать ссылку
          </Button>
          <details className="profile-invitation-details">
            <summary>Показать ссылку</summary>
            <Input
              label="Ссылка-приглашение"
              id="family-invite-link"
              value={invitation.invite_url}
              readOnly
              onFocus={(event) => event.currentTarget.select()}
            />
          </details>
          <p className="invitation-copy-status" role="status">
            {copyStatus}
          </p>
        </>
      ) : (
        <Button
          className="button-outline-pulse profile-family-action"
          disabled={disabled || busy}
          onClick={() => void issue()}
        >
          {busy ? 'Создаём ссылку…' : 'Пригласить'}
        </Button>
      )}
      {error && (
        <p className="invitation-error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
