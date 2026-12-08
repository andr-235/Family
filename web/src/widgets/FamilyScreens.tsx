import type { Account } from '../api/auth'
import { BottomNav } from '../components/BottomNav'
import { useFamilyScreen } from '../hooks/useFamilyScreen'
import { DeletedPosts } from './DeletedPosts'
import { Feed } from './Feed'
import { NewPost } from './NewPost'
import { Profile } from './Profile'
import './FamilyScreens.css'

type Props = { token: string; account: Account; busy: boolean; onLogout: () => void }

export function FamilyScreens({ token, account, busy, onLogout }: Props) {
  const { screen, navigate, openFeed, openNewPost, openProfile, openDeleted, editPost } = useFamilyScreen()
  const name = screen.name

  return (
    <div className="family-shell">
      <div key={name} className="family-screen">
        {name === 'feed' && <Feed token={token} account={account} onNewPost={openNewPost} onEdit={editPost} />}
        {name === 'new' && <NewPost token={token} onBack={openFeed} onPublished={openFeed} />}
        {screen.name === 'edit' && <NewPost token={token} post={screen.post} onBack={openFeed} onPublished={openFeed} />}
        {name === 'profile' && <Profile account={account} token={token} busy={busy} onLogout={onLogout} onDeleted={openDeleted} />}
        {name === 'deleted' && <DeletedPosts token={token} onBack={openProfile} />}
      </div>
      {(name === 'feed' || name === 'profile') && <BottomNav screen={name} onNavigate={navigate} />}
    </div>
  )
}
