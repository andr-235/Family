import { ArrowUp, Check, FolderOpen, Pin, Search } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../../api/auth'
import type { Post } from '../../api/posts'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { PostFavoriteAction } from '../posts/PostFavoriteAction'
import { useFeed } from '../../hooks/useFeed'
import { PostActions } from '../posts/PostActions'
import { PostAlbumDialog } from '../albums/PostAlbumDialog'
import { PostCard } from '../posts/PostCard'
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
  const {
    replacePost,
    posts,
    status,
    hasMore,
    showMore,
    retry,
    remove,
    deletingId,
    togglePin,
    pinning,
    hasLoaded,
    moreFailed,
    loadingMore,
    newPosts,
    showNewPosts,
    hasUnseen,
    markingSeen,
    markSeen,
  } = useFeed(token, active)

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
      {newPosts && (
        <div className="feed-new-posts">
          <Button type="button" onClick={showNewPosts}>
            <ArrowUp size={16} aria-hidden="true" /> Новые записи
          </Button>
        </div>
      )}
      {hasUnseen && (
        <Button
          type="button"
          variant="plain"
          className="feed-mark-seen"
          disabled={markingSeen || deletingId !== null || pinning}
          onClick={() => void markSeen()}
        >
          <Check size={16} aria-hidden="true" /> Отметить записи просмотренными
        </Button>
      )}
      {posts.map((post) => {
        const own = post.author_id === account.id
        const album = post.album
        return (
          <PostCard
            key={post.id}
            post={post}
            feedPreview
            token={token}
            account={account}
            label={
              <div className="feed-labels">
                {post.is_new && <span className="feed-unseen">Новая запись</span>}
                {post.pinned && (
                  <span className="feed-pin">
                    <Pin size={14} aria-hidden="true" /> Закреплено
                  </span>
                )}
                {album && (
                  <Button
                    variant="plain"
                    className="feed-album"
                    onClick={() => onOpenAlbum(album.id, post.id)}
                  >
                    <FolderOpen size={15} aria-hidden="true" /> {album.name}
                  </Button>
                )}
              </div>
            }
            actions={
              <PostActions
                postId={post.id}
                busy={deletingId !== null || pinning || markingSeen}
                deleting={deletingId === post.id}
                pinned={post.pinned}
                onPin={() => void togglePin(post.id, post.pinned)}
                favorite={
                  <PostFavoriteAction
                    token={token}
                    postId={post.id}
                    saved={post.is_favorite}
                    disabled={deletingId !== null || pinning}
                    onSavedChange={(saved) =>
                      replacePost(post.id, (item) => ({ ...item, is_favorite: saved }))
                    }
                  />
                }
                onAlbum={own ? () => setAlbumPostId(post.id) : undefined}
                zip={
                  post.attachments.some((item) => item.type === 'photo')
                    ? { token, postId: post.id }
                    : undefined
                }
                onEdit={own ? () => onEdit(post) : undefined}
                onDelete={own ? () => void remove(post.id) : undefined}
              />
            }
          />
        )
      })}
      {albumPostId && (
        <PostAlbumDialog
          key={albumPostId}
          token={token}
          postId={albumPostId}
          onClose={() => setAlbumPostId(null)}
          onSaved={(album) => {
            const post = posts.find((item) => item.id === albumPostId)
            if (post) replacePost(post.id, { ...post, album })
          }}
        />
      )}
      <div className="feed-state">
        {!hasLoaded && status === 'loading' && (
          <div className="feed-loading" role="status" aria-label="Загружаем записи…">
            {[0, 1].map((item) => (
              <div key={item} className="feed-skeleton" aria-hidden="true">
                <div className="feed-skeleton-meta">
                  <span />
                  <span />
                </div>
                <div className="feed-skeleton-photo" />
                <div className="feed-skeleton-caption" />
              </div>
            ))}
          </div>
        )}
        {loadingMore && <p role="status">Загружаем ещё записи…</p>}
        {status === 'error' && (
          <>
            <p role="alert">
              {moreFailed
                ? 'Не удалось загрузить следующие записи.'
                : 'Не удалось загрузить ленту.'}
            </p>
            <Button onClick={retry}>Повторить</Button>
          </>
        )}
        {status === 'ready' && posts.length === 0 && (
          <>
            <p>Пока нет записей. Здесь будут ваши семейные фото и истории.</p>
            <Button onClick={onNewPost}>Создать первую запись</Button>
          </>
        )}
        {status === 'ready' && hasMore && <Button onClick={showMore}>Ещё записи</Button>}
      </div>
    </main>
  )
}
