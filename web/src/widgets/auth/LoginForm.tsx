import { LogIn } from 'lucide-react'
import { useReducedMotion } from 'motion/react'
import * as m from 'motion/react-m'
import type { ComponentProps } from 'react'
import { Button } from '../../components/Button'
import { CredentialsFields } from '../../components/CredentialsFields'
import { LoginHeader } from '../../components/LoginHeader'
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
        <CredentialsFields busy={busy} />

        <Button className="button-outline-pulse" type="submit" disabled={busy}>
          <LogIn size={22} strokeWidth={1.6} aria-hidden="true" />
          {busy ? 'Входим…' : 'Войти'}
        </Button>
      </m.form>
    </main>
  )
}
