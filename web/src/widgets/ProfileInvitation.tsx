import { Button } from '../components/Button'
import { Input } from '../components/Input'
import { useIssueInvitation } from '../hooks/useInvitations'
import './Invitations.css'

const expiry = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeStyle: 'short' })

export function ProfileInvitation({ token, disabled }: { token: string; disabled: boolean }) {
  const { invitation, error, copyStatus, busy, issue, copy } = useIssueInvitation(token)

  return (
    <section className="profile-invitation" aria-label="Приглашение" aria-busy={busy}>
      {invitation ? (
        <>
          <Input label="Ссылка-приглашение" id="family-invite-link" value={invitation.invite_url} readOnly
            onFocus={(event) => event.currentTarget.select()} />
          <p>Одноразовая ссылка до <time dateTime={invitation.expires_at}>{expiry.format(new Date(invitation.expires_at))}</time>.</p>
          <Button variant="plain" className="family-profile-link" disabled={disabled} onClick={() => void copy()}>
            Скопировать ссылку
          </Button>
          <p className="invitation-copy-status" role="status">{copyStatus}</p>
        </>
      ) : (
        <Button className="button-outline-pulse" disabled={disabled || busy}
          onClick={() => void issue()}>
          {busy ? 'Создаём ссылку…' : 'Пригласить'}
        </Button>
      )}
      {error && <p className="invitation-error" role="alert">{error}</p>}
    </section>
  )
}
