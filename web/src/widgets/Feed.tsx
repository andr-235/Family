import { Bookmark, FolderOpen, Pin, Search } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../api/auth'
import type { Post } from '../api/posts'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { PostFavoriteAction } from '../components/PostFavoriteAction'
import { useFavoriteFlags } from '../hooks/useFavoriteFlags'
import { useFeed } from '../hooks/useFeed'
import { PostActions } from '../components/PostActions'
import { PostAlbumDialog } from './PostAlbumDialog'
import { PostCard } from './PostCard'
import './Feed.css'

type Props = {
  token: string
  account: Account
  onNewPost: () => void
  onEdit: (post: Post) => void
  onOpenAlbum: (albumId: string) => void
  onSearch: () => void
}

export function Feed({ token, account, onNewPost, onEdit, onOpenAlbum, onSearch }: Props) {
  const [albumPostId, setAlbumPostId] = useState<string | null>(null)
  const { replacePost, posts, status, hasMore, showMore, retry, remove, deletingId, togglePin, pinning } = useFeed(token)
  const favorites = useFavoriteFlags(token, posts)

  return (
    <main className="feed" aria-label="Семейная лента">
      <PageHeader title="Family" trailing={
        <Button type="button" variant="plain" aria-label="Поиск по записям" onClick={onSearch}>
          <Search size={22} aria-hidden="true" />
        </Button>
      } />
      {posts.map((post) => {
        const own = post.author_id === account.id
        const album = post.album
        return (
          <PostCard key={post.id} post={post} token={token} accountId={account.id} author={own ? account.login : 'Участник семьи'}
            label={<div className="feed-labels">
              {post.pinned && <span className="feed-pin"><Pin size={14} aria-hidden="true" /> Закреплено</span>}
              {album && <Button variant="plain" className="feed-album" onClick={() => onOpenAlbum(album.id)}>
                <FolderOpen size={15} aria-hidden="true" /> {album.name}
              </Button>}
            </div>}
            actions={<PostActions busy={deletingId !== null || pinning} deleting={deletingId === post.id}
              pinned={post.pinned} onPin={() => void togglePin(post.id, post.pinned)}
              favorite={favorites.savedIds
                ? <PostFavoriteAction token={token} postId={post.id} saved={favorites.savedIds.has(post.id)}
                    disabled={deletingId !== null || pinning} />
                : <Button variant="plain" disabled={!favorites.failed} onClick={favorites.retry}>
                    <Bookmark size={17} aria-hidden="true" />
                    {favorites.failed ? 'Повторить проверку избранного' : 'Проверяем избранное…'}
                  </Button>}
              onAlbum={own ? () => setAlbumPostId(post.id) : undefined}
              zip={post.photos.length ? { token, postId: post.id } : undefined}
              onEdit={own ? () => onEdit(post) : undefined}
              onDelete={own ? () => void remove(post.id) : undefined} />} />
        )
      })}
      {albumPostId && <PostAlbumDialog key={albumPostId} token={token} postId={albumPostId}
        onClose={() => setAlbumPostId(null)} onSaved={(album) => {
          const post = posts.find((item) => item.id === albumPostId)
          if (post) replacePost(post.id, { ...post, album })
        }} />}
      <div className="feed-state" aria-busy={status === 'loading'}>
        {status === 'loading' && <p role="status">Загружаем записи…</p>}
        {status === 'error' && (
          <>
            <p role="alert">Не удалось загрузить ленту.</p>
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
