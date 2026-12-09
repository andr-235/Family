import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { PasswordInput } from '../../components/PasswordInput'
import { useAccountSecurity } from '../../hooks/useAccountSecurity'
import './AccountSecurity.css'

const time = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeStyle: 'short' })
const passwordFields = [
  {
    id: 'current',
    name: 'current_password',
    label: 'Текущий пароль',
    autoComplete: 'current-password',
  },
  { id: 'new', name: 'new_password', label: 'Новый пароль', autoComplete: 'new-password' },
  {
    id: 'confirm',
    name: 'confirm_password',
    label: 'Повтори новый пароль',
    autoComplete: 'new-password',
  },
]

export function AccountSecurity({ token, onBack }: { token: string; onBack: () => void }) {
  const { sessions, load, busy, notice, retry, submitPassword, leaveOtherSessions } =
    useAccountSecurity(token)

  return (
    <main>
      <PageHeader
        title="Безопасность"
        back={{ label: 'Назад в профиль', onClick: onBack, disabled: busy !== null }}
      />
      <section className="account-security-panel" aria-labelledby="security-password-heading">
        <h2 id="security-password-heading">Смена пароля</h2>
        <p>Смена пароля завершит все другие сеансы этого аккаунта.</p>
        <form className="account-security-form" onSubmit={(event) => void submitPassword(event)}>
          {passwordFields.map(({ id, name, label, autoComplete }) => (
            <PasswordInput
              key={id}
              id={`security-${id}-password`}
              name={name}
              label={label}
              placeholder={label}
              autoComplete={autoComplete}
              required
              readOnly={busy !== null}
            />
          ))}
          {notice?.action === 'password' && (
            <p
              className="account-security-notice"
              data-error={notice.error}
              role={notice.error ? 'alert' : 'status'}
            >
              {notice.message}
            </p>
          )}
          <Button type="submit" disabled={busy !== null}>
            {busy === 'password' ? 'Меняем пароль…' : 'Сменить пароль'}
          </Button>
        </form>
      </section>
      <section className="account-security-panel" aria-labelledby="security-sessions-heading">
        <h2 id="security-sessions-heading">Активные сеансы</h2>
        {load === 'loading' && <p role="status">Загружаем сеансы…</p>}
        {load === 'error' && (
          <>
            <p role="alert">Не удалось загрузить сеансы.</p>
            <Button variant="plain" className="family-profile-link" onClick={retry}>
              Повторить
            </Button>
          </>
        )}
        {load === 'ready' && (
          <>
            <ul className="account-security-sessions">
              {sessions.map((session) => (
                <li key={session.id}>
                  <strong>{session.current ? 'Этот сеанс' : 'Другой сеанс'}</strong>
                  <span>
                    Вход:{' '}
                    <time dateTime={session.created_at}>
                      {time.format(new Date(session.created_at))}
                    </time>
                  </span>
                  <span>
                    Истекает:{' '}
                    <time dateTime={session.expires_at}>
                      {time.format(new Date(session.expires_at))}
                    </time>
                  </span>
                </li>
              ))}
            </ul>
            {sessions.some((session) => !session.current) ? (
              <Button
                variant="plain"
                className="family-profile-link"
                disabled={busy !== null}
                onClick={() => void leaveOtherSessions()}
              >
                {busy === 'sessions' ? 'Завершаем сеансы…' : 'Выйти на других устройствах'}
              </Button>
            ) : (
              <p>Других активных сеансов нет.</p>
            )}
          </>
        )}
        {notice?.action === 'sessions' && (
          <p
            className="account-security-notice"
            data-error={notice.error}
            role={notice.error ? 'alert' : 'status'}
          >
            {notice.message}
          </p>
        )}
      </section>
    </main>
  )
}
