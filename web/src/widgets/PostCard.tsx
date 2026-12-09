import type { ReactNode } from 'react'
import type { Post } from '../api/posts'
import { PostHeart } from '../components/PostHeart'
import { PostMeta } from '../components/PostMeta'
import { PostPhotoCarousel } from '../components/PostPhotoCarousel'
import { PostComments } from './PostComments'

type Props = {
  post: Post
  token: string
  author: string
  accountId: string
  label?: ReactNode
  actions?: ReactNode
  initialPhotoId?: string
}

export function PostCard({ post, token, author, accountId, label, actions, initialPhotoId }: Props) {
  const own = post.author_id === accountId
  return (
    <article className="feed-post" aria-label="Запись">
      {label}
      <PostMeta author={author} createdAt={post.created_at} actions={actions} />
      <PostPhotoCarousel postId={post.id} photos={post.photos} token={token} initialPhotoId={initialPhotoId} />
      {post.text && <p className="feed-caption">{post.text}</p>}
      <PostHeart key={post.id} postId={post.id} token={token} hearted={post.hearted} own={own} />
      <PostComments postId={post.id} token={token} accountId={accountId} unreadId={post.unread_comment_id} />
    </article>
  )
}
