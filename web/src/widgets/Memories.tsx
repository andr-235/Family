import { ChevronLeft } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../api/auth'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { usePostPages } from '../hooks/usePostPages'
import { PostCard } from './PostCard'
import './Feed.css'

type Props = { token: string; account: Account; onBack: () => void }

function localDay() {
  const today = new Date()
  const month = String(today.getMonth() + 1).padStart(2, '0')
  const day = String(today.getDate()).padStart(2, '0')
  return `${today.getFullYear()}-${month}-${day}`
}

export function Memories({ token, account, onBack }: Props) {
  const [day] = useState(localDay)
  const { posts, status, hasMore, showMore, retry } = usePostPages(token, { memoriesDay: day })

  return (
    <main>
      <PageHeader title="В этот день" leading={
        <Button variant="plain" aria-label="Назад в профиль" onClick={onBack}>
          <ChevronLeft size={22} aria-hidden="true" />
        </Button>
      } />
      {posts.map((post) => (
        <PostCard key={post.id} post={post} token={token} accountId={account.id}
          author={post.author_id === account.id ? account.login : 'Участник семьи'}
          label={<time className="feed-pin" dateTime={post.event_date ?? post.created_at}>
            {(post.event_date ?? post.created_at).slice(0, 4)} г.
          </time>} />
      ))}
      <div className="feed-state" aria-busy={status === 'loading'}>
        {status === 'loading' && <p role="status">Загружаем воспоминания…</p>}
        {status === 'error' && (
          <>
            <p role="alert">Не удалось загрузить воспоминания.</p>
            <Button onClick={retry}>Повторить</Button>
          </>
        )}
        {status === 'ready' && posts.length === 0 && <p>В этот день пока нет воспоминаний.</p>}
        {status === 'ready' && hasMore && <Button onClick={showMore}>Смотреть более ранние записи</Button>}
      </div>
    </main>
  )
}
