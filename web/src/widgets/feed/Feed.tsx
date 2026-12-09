import { ArrowUp, Check, Search } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../../api/auth'
import type { Post } from '../../api/posts'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { useFeed } from '../../hooks/useFeed'
import { PostAlbumDialog } from '../albums/PostAlbumDialog'
import { FeedPost } from './FeedPost'
import { FeedStatus } from './FeedStatus'
import './Feed.css'

type Props = {
  token: string
  account: Account
  onNewPost: () => void
  onEdit: (post: Post) => void
  onOpenAlbum: (albumId: string, postId: string) => void
  active?: boolean
  onSearch: () => void
}

export function Feed({
  token,
  account,
  onNewPost,
  onEdit,
  onOpenAlbum,
  onSearch,
  active = true,
}: Props) {
  const [albumPostId, setAlbumPostId] = useState<string | null>(null)
  const feed = useFeed(token, active)

  return (
    <main className="feed" aria-label="Семейная лента">
      <PageHeader
        title="Family"
        trailing={
          <Button type="button" variant="plain" aria-label="Поиск по записям" onClick={onSearch}>
            <Search size={22} aria-hidden="true" />
          </Button>
        }
      />
      {feed.newPosts && (
        <div className="feed-new-posts">
          <Button type="button" onClick={feed.showNewPosts}>
            <ArrowUp size={16} aria-hidden="true" /> Новые записи
          </Button>
        </div>
      )}
      {feed.hasUnseen && (
        <Button
          type="button"
          variant="plain"
          className="feed-mark-seen"
          disabled={feed.markingSeen || feed.deletingId !== null || feed.pinning}
          onClick={() => void feed.markSeen()}
        >
          <Check size={16} aria-hidden="true" /> Отметить записи просмотренными
        </Button>
      )}
      {feed.posts.map((post) => (
        <FeedPost
          key={post.id}
          post={post}
          token={token}
          account={account}
          actions={feed}
          onEdit={onEdit}
          onOpenAlbum={onOpenAlbum}
          onChooseAlbum={setAlbumPostId}
        />
      ))}
      {albumPostId && (
        <PostAlbumDialog
          key={albumPostId}
          token={token}
          postId={albumPostId}
          onClose={() => setAlbumPostId(null)}
          onSaved={(album) => feed.replacePost(albumPostId, (post) => ({ ...post, album }))}
        />
      )}
      <FeedStatus page={feed} onNewPost={onNewPost} />
    </main>
  )
}
