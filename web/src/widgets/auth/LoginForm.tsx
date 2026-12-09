import { LogIn } from 'lucide-react'
import { useReducedMotion } from 'motion/react'
import * as m from 'motion/react-m'
import type { ComponentProps } from 'react'
import { Button } from '../../components/Button'
import { Input } from '../../components/Input'
import { LoginHeader } from './LoginHeader'
import { PasswordInput } from '../../components/PasswordInput'
import './LoginForm.css'

type Props = {
  onSubmit: (login: string, password: string) => Promise<void>
  busy: boolean
}

export function LoginForm({ onSubmit, busy }: Props) {
  const reduceMotion = useReducedMotion()

  const submit: ComponentProps<'form'>['onSubmit'] = (event) => {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    void onSubmit(String(values.get('login') ?? ''), String(values.get('password') ?? ''))
  }

  return (
    <main className="login">
      <LoginHeader />
      <m.form
        className="login-form"
        onSubmit={submit}
        aria-busy={busy}
        initial={reduceMotion ? false : { opacity: 0.65, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, ease: 'easeOut' }}
      >
        <Input
          label="Логин"
          id="login"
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
          id="password"
          name="password"
          placeholder="Пароль"
          autoComplete="current-password"
          required
          readOnly={busy}
        />

        <Button className="button-outline-pulse" type="submit" disabled={busy}>
          <LogIn size={22} strokeWidth={1.6} aria-hidden="true" />
          {busy ? 'Входим…' : 'Войти'}
        </Button>
      </m.form>
    </main>
  )
}
