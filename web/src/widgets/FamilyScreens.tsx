import type { Account } from '../api/auth'
import { BottomNav } from '../components/BottomNav'
import { useFamilyScreen } from '../hooks/useFamilyScreen'
import { Feed } from './Feed'
import { NewPost } from './NewPost'
import { Profile } from './Profile'
import './FamilyScreens.css'

type Props = { token: string; account: Account; busy: boolean; onLogout: () => void }

export function FamilyScreens({ token, account, busy, onLogout }: Props) {
  const { screen, navigate, openFeed, openNewPost } = useFamilyScreen()

  return (
    <div className="family-shell">
      <div key={screen} className="family-screen">
        {screen === 'feed' && <Feed token={token} account={account} onNewPost={openNewPost} />}
        {screen === 'new' && <NewPost token={token} onBack={openFeed} onPublished={openFeed} />}
        {screen === 'profile' && <Profile account={account} busy={busy} onLogout={onLogout} />}
      </div>
      {screen !== 'new' && <BottomNav screen={screen} onNavigate={navigate} />}
    </div>
  )
}
