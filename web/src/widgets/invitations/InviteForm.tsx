import type { FormEvent } from 'react'
import { Button } from '../../components/Button'
import { CredentialsFields } from '../../components/CredentialsFields'
import { LoginHeader } from '../../components/LoginHeader'
import { useAcceptInvitation } from '../../hooks/useInvitations'
import '../auth/LoginForm.css'
import './Invitations.css'

type Props = { token: string; onLogin: () => void; onAccepted: () => void }

export function InviteForm({ token, onLogin, onAccepted }: Props) {
  const { busy, error, invalid, accept } = useAcceptInvitation(token, onAccepted)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    void accept(String(values.get('login') ?? ''), String(values.get('password') ?? ''))
  }

  return (
    <main className="login">
      <LoginHeader title="Приглашение" />
      {invalid ? (
        <div className="login-form invitation-form">
          <p role="alert">
            {error || 'В ссылке нет приглашения. Открой исходную ссылку от владельца.'}
          </p>
          <Button onClick={onLogin}>Вернуться ко входу</Button>
        </div>
      ) : (
        <form className="login-form invitation-form" onSubmit={submit} aria-busy={busy}>
          <p>Создай аккаунт, чтобы открыть семейную ленту.</p>
          <CredentialsFields busy={busy} mode="invite" />
          {error && (
            <p className="invitation-error" role="alert">
              {error}
            </p>
          )}
          <Button type="submit" className="button-outline-pulse" disabled={busy}>
            {busy ? 'Создаём аккаунт…' : 'Создать аккаунт'}
          </Button>
          <Button variant="plain" className="invitation-back" onClick={onLogin} disabled={busy}>
            Вернуться ко входу
          </Button>
        </form>
      )}
    </main>
  )
}
