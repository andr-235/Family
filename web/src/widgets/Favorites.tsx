import { ChevronLeft } from 'lucide-react'
import type { Account } from '../api/auth'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { PostFavoriteAction } from '../components/PostFavoriteAction'
import { usePostPages } from '../hooks/usePostPages'
import { PostCard } from './PostCard'
import './Feed.css'

type Props = { token: string; account: Account; onBack: () => void }

export function Favorites({ token, account, onBack }: Props) {
  const { posts, status, hasMore, showMore, retry, reload } = usePostPages(token, { favorites: true })

  return (
    <main>
      <PageHeader title="Избранное" leading={
        <Button variant="plain" aria-label="Назад в профиль" onClick={onBack}>
          <ChevronLeft size={22} aria-hidden="true" />
        </Button>
      } />
      {posts.map((post) => (
        <PostCard key={post.id} post={post} token={token} accountId={account.id}
          author={post.author_id === account.id ? account.login : 'Участник семьи'}
          actions={<PostFavoriteAction token={token} postId={post.id} saved compact onRemoved={reload} />} />
      ))}
      <div className="feed-state" aria-busy={status === 'loading'}>
        {status === 'loading' && <p role="status">Загружаем избранное…</p>}
        {status === 'error' && (
          <>
            <p role="alert">Не удалось загрузить избранное.</p>
            <Button onClick={retry}>Повторить</Button>
          </>
        )}
        {status === 'ready' && posts.length === 0 && <p>Пока нет избранных записей.</p>}
        {status === 'ready' && hasMore && <Button onClick={showMore}>Ещё записи</Button>}
      </div>
    </main>
  )
}
