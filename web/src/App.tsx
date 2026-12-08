import { Button } from './components/Button'
import { useAuthStore } from './stores/auth'
import { LoginForm } from './widgets/LoginForm'

export default function App() {
  const account = useAuthStore((state) => state.signedIn?.account)
  const busy = useAuthStore((state) => state.busy)
  const login = useAuthStore((state) => state.login)
  const logout = useAuthStore((state) => state.logout)

  if (!account) {
    return <LoginForm onSubmit={login} busy={busy} />
  }

  return (
    <main className="signed-in">
      <h1>Вход выполнен</h1>
      <p>Ты вошёл как <strong>{account.login}</strong>.</p>
      <Button disabled={busy}
        onClick={() => void logout()}>
        {busy ? 'Выходим…' : 'Выйти'}
      </Button>
    </main>
  )
}
