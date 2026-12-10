import { lazy, Suspense, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { useAuthStore } from './stores/auth'
import { InviteForm } from './widgets/invitations/InviteForm'
import { LoginForm } from './widgets/auth/LoginForm'

const SignedInFamily = lazy(() => import('./widgets/shell/SignedInFamily'))

function readInvitation() {
  if (!/^\/invite\/?$/.test(window.location.pathname)) return null
  return { token: new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '' }
}

function readLinkedPost() {
  const match = /^\/posts\/([\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12})\/?$/i.exec(
    window.location.pathname,
  )
  return match?.[1]
}

export default function App() {
  const signedIn = useAuthStore((state) => state.signedIn)
  const busy = useAuthStore((state) => state.busy)
  const login = useAuthStore((state) => state.login)
  const logout = useAuthStore((state) => state.logout)
  const [invite, setInvite] = useState(readInvitation)
  const [chatRequest, setChatRequest] = useState(() =>
    /^[/]chat[/]?$/.test(window.location.pathname) ? 1 : 0,
  )

  useEffect(() => {
    const worker = navigator.serviceWorker
    const openChat = (event: MessageEvent) => {
      if (event.data?.type === 'family.open-chat') setChatRequest((count) => count + 1)
    }
    worker?.addEventListener('message', openChat)
    return () => worker?.removeEventListener('message', openChat)
  }, [])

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
    return (
      <InviteForm
        key={invite.token}
        token={invite.token}
        onLogin={leaveInvitation}
        onAccepted={() => {
          leaveInvitation()
          toast.success('Аккаунт создан. Теперь войди.')
        }}
      />
    )
  }

  if (!signedIn) return <LoginForm onSubmit={login} busy={busy} />

  const { session, account } = signedIn
  return (
    <Suspense
      fallback={
        <main className="family-loading" role="status">
          Открываем семейную ленту…
        </main>
      }
    >
      <SignedInFamily
        key={account.id + ':' + session.expires_at}
        session={session}
        account={account}
        busy={busy}
        linkedPostId={readLinkedPost()}
        chatRequest={chatRequest}
        onLogout={() => void logout()}
      />
    </Suspense>
  )
}
