import type { ReactNode } from 'react'
import type { Account } from '../../api/auth'
import type { Post } from '../../api/posts'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import type { usePostPages } from '../../hooks/usePostPages'
import { PostCard } from '../posts/PostCard'
import './Feed.css'

type Props = {
  title: string
  loadingText: string
  errorText: string
  emptyText: string
  moreText: string
  token: string
  account: Account
  onBack: () => void
  page: Pick<ReturnType<typeof usePostPages>, 'posts' | 'status' | 'hasMore' | 'showMore' | 'retry'>
  labelFor?: (post: Post) => ReactNode
  actionsFor?: (post: Post) => ReactNode
}

export function PostCollection({
  title,
  loadingText,
  errorText,
  emptyText,
  moreText,
  token,
  account,
  onBack,
  page,
  labelFor,
  actionsFor,
}: Props) {
  const { posts, status, hasMore, showMore, retry } = page

  return (
    <main>
      <PageHeader title={title} back={{ label: 'Назад в профиль', onClick: onBack }} />
      {posts.map((post) => (
        <PostCard
          key={post.id}
          post={post}
          token={token}
          account={account}
          label={labelFor?.(post)}
          actions={actionsFor?.(post)}
        />
      ))}
      <div className="feed-state" aria-busy={status === 'loading'}>
        {status === 'loading' && <p role="status">{loadingText}</p>}
        {status === 'error' && (
          <>
            <p role="alert">{errorText}</p>
            <Button onClick={retry}>Повторить</Button>
          </>
        )}
        {status === 'ready' && posts.length === 0 && <p>{emptyText}</p>}
        {status === 'ready' && hasMore && <Button onClick={showMore}>{moreText}</Button>}
      </div>
    </main>
  )
}
