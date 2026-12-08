import type { Account } from '../api/auth'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { useFeed } from '../hooks/useFeed'
import { PostCard } from './PostCard'
import './Feed.css'

type Props = {
  token: string
  account: Account
  onNewPost: () => void
}

export function Feed({ token, account, onNewPost }: Props) {
  const { feed, loading, showMore, retry } = useFeed(token)

  return (
    <main className="feed" aria-label="Семейная лента">
      <PageHeader title="Family" />
      {feed?.posts.map((post) => (
        <PostCard key={post.id} post={post} token={token} author={post.author_id === account.id ? account.login : 'Участник семьи'} />
      ))}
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
