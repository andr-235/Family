import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import type { Account, Session } from './api/auth'
import { useAuthStore } from './stores/auth'
import { FamilyScreens } from './widgets/FamilyScreens'
import { InviteForm } from './widgets/InviteForm'
import { LoginForm } from './widgets/LoginForm'

function readInvitation() {
  if (!/^\/invite\/?$/.test(window.location.pathname)) return null
  return { token: new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '' }
}

export default function App() {
  const signedIn = useAuthStore((state) => state.signedIn)
  const busy = useAuthStore((state) => state.busy)
  const login = useAuthStore((state) => state.login)
  const logout = useAuthStore((state) => state.logout)
  const [invite, setInvite] = useState(readInvitation)

  useEffect(() => {
    const updateInvitation = () => setInvite(readInvitation())
    window.addEventListener('hashchange', updateInvitation)
    return () => window.removeEventListener('hashchange', updateInvitation)
  }, [])

  useEffect(() => {
    if (invite) window.history.replaceState(null, '', '/invite')
  }, [invite])

  function leaveInvitation() {
    window.history.replaceState(null, '', '/')
    setInvite(null)
  }

  if (invite) {
    return <InviteForm key={invite.token} token={invite.token} onLogin={leaveInvitation} onAccepted={() => {
      leaveInvitation()
      toast.success('Аккаунт создан. Теперь войди.')
    }} />
  }

  if (!signedIn) return <LoginForm onSubmit={login} busy={busy} />

  const { session, account } = signedIn
  return <SignedInFamily key={account.id + ':' + session.expires_at}
    session={session} account={account} busy={busy} onLogout={() => void logout()} />
}

function SignedInFamily({ session, account, busy, onLogout }: {
  session: Session
  account: Account
  busy: boolean
  onLogout: () => void
}) {
  const [queryClient] = useState(() => new QueryClient())

  useEffect(() => useAuthStore.subscribe((state) => {
    if (state.signedIn?.session !== session) {
      void queryClient.cancelQueries()
      queryClient.clear()
    }
  }), [queryClient, session])

  return (
    <QueryClientProvider client={queryClient}>
      <FamilyScreens token={session.access_token} account={account} busy={busy} onLogout={onLogout} />
    </QueryClientProvider>
  )
}
