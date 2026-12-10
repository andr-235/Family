import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import type { Account, Session } from '../../api/auth'
import { useAuthStore } from '../../stores/auth'
import { FamilyScreens } from './FamilyScreens'

type Props = {
  session: Session
  account: Account
  busy: boolean
  linkedPostId?: string
  chatRequest: number
  onLogout: () => void
}

export default function SignedInFamily({
  session,
  account,
  busy,
  linkedPostId,
  chatRequest,
  onLogout,
}: Props) {
  const [queryClient] = useState(() => new QueryClient())

  useEffect(
    () =>
      useAuthStore.subscribe((state) => {
        if (state.signedIn?.session !== session) {
          void queryClient.cancelQueries()
          queryClient.clear()
        }
      }),
    [queryClient, session],
  )

  return (
    <QueryClientProvider client={queryClient}>
      <FamilyScreens
        key={session.access_token}
        token={session.access_token}
        account={account}
        busy={busy}
        linkedPostId={linkedPostId}
        chatRequest={chatRequest}
        onLogout={onLogout}
      />
    </QueryClientProvider>
  )
}
