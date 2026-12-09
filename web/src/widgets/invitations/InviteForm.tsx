import type { FormEvent } from 'react'
import { Button } from '../../components/Button'
import { Input } from '../../components/Input'
import { LoginHeader } from '../auth/LoginHeader'
import { PasswordInput } from '../../components/PasswordInput'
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
          <Input
            label="Логин"
            id="invite-login"
            name="login"
            placeholder="Логин"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            required
            readOnly={busy}
          />
          <PasswordInput
            label="Пароль"
            id="invite-password"
            name="password"
            placeholder="Пароль"
            autoComplete="new-password"
            required
            readOnly={busy}
          />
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
