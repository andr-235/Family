import { useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { Button } from '../../components/Button'
import { useChatConnection } from '../../hooks/useChatConnection'
import { useChatComposer } from '../../hooks/useChatComposer'
import { useChatPush } from '../../hooks/useChatPush'
import { ChatScreen } from '../chat/ChatScreen'
import type { Post } from '../../api/posts'
import type { Account } from '../../api/auth'
import { HouseholdProfiles } from './HouseholdProfiles'
import { BottomNav } from './BottomNav'
import { useFamilyScreen } from '../../hooks/useFamilyScreen'
import { updateFeedPost } from '../../hooks/usePostPages'
import { AccountSecurity } from '../profile/AccountSecurity'
import { Albums } from '../albums/Albums'
import { PostDetailScreen } from '../posts/PostDetailScreen'
import { Favorites } from '../feed/Favorites'
import { Feed } from '../feed/Feed'
import { Memories } from '../feed/Memories'
import { NewPost } from '../posts/composer/NewPost'
import { PhotoArchive } from '../archive/PhotoArchive'
import { Profile } from '../profile/Profile'
import { SearchPosts } from '../feed/SearchPosts'
import { StorageUsage } from '../profile/StorageUsage'
import './FamilyScreens.css'

type Props = {
  token: string
  account: Account
  busy: boolean
  linkedPostId?: string
  chatRequest: number
  onLogout: () => void
}

export function FamilyScreens({
  token,
  account,
  busy,
  linkedPostId,
  chatRequest,
  onLogout,
}: Props) {
  const {
    screen,
    navigate,
    openFeed,
    openNewPost,
    openProfile,
    openMemories,
    openFavorites,
    openSecurity,
    openSearch,
    openStorage,
    openArchive,
    openAlbums,
    openAlbumFromFeed,
    editPost,
  } = useFamilyScreen(linkedPostId, chatRequest)
  const name = screen.name
  const keepFeed =
    name === 'feed' || name === 'edit' || (name === 'albums' && Boolean(screen.albumId))
  const queryClient = useQueryClient()
  const chat = useChatConnection(token)
  const chatComposer = useChatComposer(token)
  const push = useChatPush(token, account.id, name)

  function saveEdit(post?: Post) {
    if (post) updateFeedPost(queryClient, post)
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
            <Feed
              token={token}
              account={account}
              active={name === 'feed'}
              onNewPost={openNewPost}
              onEdit={editPost}
              onOpenAlbum={openAlbumFromFeed}
              onSearch={openSearch}
            />
          </div>
        )}
        {name !== 'feed' && (
          <div key={name} className="family-screen">
            {name === 'chat' && (
              <ChatScreen
                token={token}
                accountId={account.id}
                state={chat.data}
                stateUpdatedAt={chat.dataUpdatedAt}
                composer={chatComposer}
                stateError={chat.isError}
                retryState={() => void chat.refetch()}
              />
            )}
            {screen.name === 'linked-post' && (
              <PostDetailScreen
                key={screen.postId}
                token={token}
                account={account}
                postId={screen.postId}
                backLabel="Назад в ленту"
                onBack={closeLinkedPost}
              />
            )}
            {name === 'new' && (
              <NewPost
                token={token}
                accountId={account.id}
                onBack={openFeed}
                onPublished={openFeed}
              />
            )}
            {screen.name === 'edit' && (
              <NewPost
                token={token}
                accountId={account.id}
                post={screen.post}
                onBack={openFeed}
                onPublished={saveEdit}
              />
            )}
            {name === 'profile' && (
              <Profile
                account={account}
                token={token}
                busy={busy}
                onLogout={onLogout}
                onMemories={openMemories}
                onFavorites={openFavorites}
                push={push}
                onSecurity={openSecurity}
                onStorage={openStorage}
                onArchive={openArchive}
                onAlbums={openAlbums}
              />
            )}
            {name === 'archive' && (
              <PhotoArchive key={account.id} token={token} account={account} onBack={openProfile} />
            )}
            {screen.name === 'albums' && (
              <Albums
                token={token}
                account={account}
                initialAlbumId={screen.albumId}
                onBack={screen.albumId ? openFeed : openProfile}
              />
            )}
            {name === 'security' && <AccountSecurity token={token} onBack={openProfile} />}
            {name === 'search' && <SearchPosts token={token} account={account} onBack={openFeed} />}
            {name === 'storage' && <StorageUsage token={token} onBack={openProfile} />}
            {name === 'favorites' && (
              <Favorites token={token} account={account} onBack={openProfile} />
            )}
            {name === 'memories' && (
              <Memories token={token} account={account} onBack={openProfile} />
            )}
          </div>
        )}
        {name === 'feed' && (
          <Button
            className="family-new-post button-outline-pulse"
            aria-label="Новая запись"
            onClick={openNewPost}
          >
            <Plus size={23} aria-hidden="true" />
          </Button>
        )}
        {(name === 'feed' || name === 'profile' || name === 'chat') && (
          <BottomNav screen={name} unread={chat.data?.unread_count ?? 0} onNavigate={navigate} />
        )}
      </div>
    </HouseholdProfiles>
  )
}
