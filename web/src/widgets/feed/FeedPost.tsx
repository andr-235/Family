import { FolderOpen, Pin } from 'lucide-react'
import type { Account } from '../../api/auth'
import type { Post } from '../../api/posts'
import { Button } from '../../components/Button'
import type { useFeed } from '../../hooks/useFeed'
import { PostActions } from '../posts/PostActions'
import { PostCard } from '../posts/PostCard'
import { PostFavoriteAction } from '../posts/PostFavoriteAction'

type Props = {
  post: Post
  token: string
  account: Pick<Account, 'id' | 'login'>
  actions: Pick<
    ReturnType<typeof useFeed>,
    'deletingId' | 'pinning' | 'markingSeen' | 'remove' | 'togglePin' | 'replacePost'
  >
  onEdit: (post: Post) => void
  onOpenAlbum: (albumId: string, postId: string) => void
  onChooseAlbum: (postId: string) => void
}

export function FeedPost({
  post,
  token,
  account,
  actions,
  onEdit,
  onOpenAlbum,
  onChooseAlbum,
}: Props) {
  const { id, album, pinned } = post
  const own = post.author_id === account.id
  const { deletingId, pinning, markingSeen, remove, togglePin, replacePost } = actions
  const changingPost = deletingId !== null || pinning
  const hasPhotos = post.attachments.some((item) => item.type === 'photo')

  return (
    <PostCard
      post={post}
      feedPreview
      token={token}
      account={account}
      label={
        <div className="feed-labels">
          {post.is_new && <span className="feed-unseen">Новая запись</span>}
          {pinned && (
            <span className="feed-pin">
              <Pin size={14} aria-hidden="true" /> Закреплено
            </span>
          )}
          {album && (
            <Button
              variant="plain"
              className="feed-album"
              onClick={() => onOpenAlbum(album.id, id)}
            >
              <FolderOpen size={15} aria-hidden="true" /> {album.name}
            </Button>
          )}
        </div>
      }
      actions={
        <PostActions
          postId={id}
          busy={changingPost || markingSeen}
          deleting={deletingId === id}
          pinned={pinned}
          onPin={() => void togglePin(id, pinned)}
          favorite={
            <PostFavoriteAction
              token={token}
              postId={id}
              saved={post.is_favorite}
              disabled={changingPost}
              onSavedChange={(saved) =>
                replacePost(id, (item) => ({ ...item, is_favorite: saved }))
              }
            />
          }
          onAlbum={own ? () => onChooseAlbum(id) : undefined}
          zipToken={hasPhotos ? token : undefined}
          onEdit={own ? () => onEdit(post) : undefined}
          onDelete={own ? () => void remove(id) : undefined}
        />
      }
    />
  )
}
