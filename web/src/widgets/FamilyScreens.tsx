import { useState } from 'react'
import type { Post } from '../api/posts'
import type { Account } from '../api/auth'
import { HouseholdProfiles } from './HouseholdProfiles'
import { BottomNav } from '../components/BottomNav'
import { useFamilyScreen } from '../hooks/useFamilyScreen'
import { AccountSecurity } from './AccountSecurity'
import { Albums } from './Albums'
import { ArchivedPost } from './ArchivedPost'
import { DeletedPosts } from './DeletedPosts'
import { Favorites } from './Favorites'
import { Feed } from './Feed'
import { Memories } from './Memories'
import { NewPost } from './NewPost'
import { PhotoArchive } from './PhotoArchive'
import { Profile } from './Profile'
import { SearchPosts } from './SearchPosts'
import { StorageUsage } from './StorageUsage'
import { WhatsNew } from './WhatsNew'
import './FamilyScreens.css'

type Props = { token: string; account: Account; busy: boolean; linkedPostId?: string; onLogout: () => void }

export function FamilyScreens({ token, account, busy, linkedPostId, onLogout }: Props) {
  const { screen, navigate, openFeed, openNewPost, openProfile, openMemories, openWhatsNew, openFavorites, openSecurity, openSearch, openStorage, openDeleted, openArchive, openAlbums, openAlbumFromFeed, editPost } = useFamilyScreen(linkedPostId)
  const name = screen.name
  const keepFeed = name === 'feed' || name === 'edit' || (name === 'albums' && Boolean(screen.albumId))
  const [updatedPost, setUpdatedPost] = useState<Post>()

  function saveEdit(post?: Post) {
    setUpdatedPost(post)
    openFeed()
  }

  function closeLinkedPost() {
    window.history.replaceState(window.history.state, '', '/')
    openFeed()
  }

  return (
    <HouseholdProfiles key={token} token={token}>
      <div className="family-shell">
        {keepFeed && (
          <div className="family-screen" hidden={name !== 'feed'}>
            <Feed token={token} account={account} active={name === 'feed'} updatedPost={updatedPost}
              onUpdateApplied={() => setUpdatedPost(undefined)}
              onNewPost={openNewPost} onEdit={editPost} onOpenAlbum={openAlbumFromFeed} onSearch={openSearch} />
          </div>
        )}
        {name !== 'feed' && <div key={name} className="family-screen">
          {screen.name === 'linked-post' && <ArchivedPost key={screen.postId} token={token} account={account}
            postId={screen.postId} backLabel="Назад в ленту" onBack={closeLinkedPost} />}
          {name === 'new' && <NewPost token={token} accountId={account.id} onBack={openFeed} onPublished={openFeed} />}
          {screen.name === 'edit' && <NewPost token={token} accountId={account.id} post={screen.post} onBack={openFeed} onPublished={saveEdit} />}
          {name === 'profile' && <Profile account={account} token={token} busy={busy} onLogout={onLogout} onMemories={openMemories} onWhatsNew={openWhatsNew} onFavorites={openFavorites} onSecurity={openSecurity} onStorage={openStorage} onDeleted={openDeleted} onArchive={openArchive} onAlbums={openAlbums} />}
          {name === 'archive' && <PhotoArchive key={account.id} token={token} account={account} onBack={openProfile} />}
          {screen.name === 'albums' && <Albums token={token} account={account} initialAlbumId={screen.albumId}
            onBack={screen.albumId ? openFeed : openProfile} />}
          {name === 'security' && <AccountSecurity token={token} onBack={openProfile} />}
          {name === 'search' && <SearchPosts token={token} account={account} onBack={openFeed} />}
          {name === 'storage' && <StorageUsage token={token} onBack={openProfile} />}
          {name === 'favorites' && <Favorites token={token} account={account} onBack={openProfile} />}
          {name === 'whats-new' && <WhatsNew token={token} account={account} onBack={openProfile} />}
          {name === 'memories' && <Memories token={token} account={account} onBack={openProfile} />}
          {name === 'deleted' && <DeletedPosts token={token} onBack={openProfile} />}
        </div>}
        {(name === 'feed' || name === 'profile') && <BottomNav screen={name} onNavigate={navigate} />}
      </div>
    </HouseholdProfiles>
  )
}
