import { Input } from './Input'
import { PasswordInput } from './PasswordInput'

type Props = {
  busy: boolean
  mode?: 'login' | 'invite'
}

export function CredentialsFields({ busy, mode = 'login' }: Props) {
  const prefix = mode === 'invite' ? 'invite-' : ''

  return (
    <>
      <Input
        label="Логин"
        id={`${prefix}login`}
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
        id={`${prefix}password`}
        name="password"
        placeholder="Пароль"
        autoComplete={mode === 'invite' ? 'new-password' : 'current-password'}
        required
        readOnly={busy}
      />
    </>
  )
}
