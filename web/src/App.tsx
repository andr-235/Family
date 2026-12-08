import { useAuthStore } from './stores/auth'
import { FamilyScreens } from './widgets/FamilyScreens'
import { LoginForm } from './widgets/LoginForm'

export default function App() {
  const signedIn = useAuthStore((state) => state.signedIn)
  const busy = useAuthStore((state) => state.busy)
  const login = useAuthStore((state) => state.login)
  const logout = useAuthStore((state) => state.logout)

  if (!signedIn) return <LoginForm onSubmit={login} busy={busy} />

  const { session, account } = signedIn
  return <FamilyScreens token={session.access_token} account={account}
    busy={busy} onLogout={() => void logout()} />
}
