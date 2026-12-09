import type { Account } from '../api/auth'
import type { Post } from '../api/posts'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { useFeed } from '../hooks/useFeed'
import { PostActions } from '../components/PostActions'
import { PostCard } from './PostCard'
import './Feed.css'

type Props = {
  token: string
  account: Account
  onNewPost: () => void
  onEdit: (post: Post) => void
}

export function Feed({ token, account, onNewPost, onEdit }: Props) {
  const { feed, loading, showMore, retry, remove, deletingId } = useFeed(token)

  return (
    <main className="feed" aria-label="Семейная лента">
      <PageHeader title="Family" />
      {feed?.posts.map((post) => {
        const own = post.author_id === account.id
        return (
          <PostCard key={post.id} post={post} token={token} own={own} author={own ? account.login : 'Участник семьи'}
            actions={own && <PostActions busy={deletingId !== null} deleting={deletingId === post.id}
              onEdit={() => onEdit(post)} onDelete={() => void remove(post.id)} />} />
        )
      })}
      <div className="feed-state" aria-busy={loading}>
        {loading && <p role="status">Загружаем записи…</p>}
        {!loading && feed?.failed && (
          <>
            <p role="alert">Не удалось загрузить ленту.</p>
            <Button onClick={retry}>Повторить</Button>
          </>
        )}
        {!loading && !feed?.failed && feed?.posts.length === 0 && (
          <>
            <p>Пока нет записей. Здесь будут ваши семейные фото и истории.</p>
            <Button onClick={onNewPost}>Создать первую запись</Button>
          </>
        )}
        {!loading && feed?.nextOffset != null && <Button onClick={showMore}>Ещё записи</Button>}
      </div>
    </main>
  )
}
