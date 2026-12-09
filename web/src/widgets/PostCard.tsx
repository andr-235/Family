import type { ReactNode } from 'react'
import type { Post } from '../api/posts'
import { PostHeart } from '../components/PostHeart'
import { PostMeta } from '../components/PostMeta'
import { PostPhotoCarousel } from '../components/PostPhotoCarousel'

type Props = {
  post: Post
  token: string
  author: string
  own: boolean
  actions?: ReactNode
  initialPhotoId?: string
}

export function PostCard({ post, token, author, own, actions, initialPhotoId }: Props) {
  return (
    <article className="feed-post" aria-label="Запись">
      <PostMeta author={author} createdAt={post.created_at} actions={actions} />
      <PostPhotoCarousel postId={post.id} photos={post.photos} token={token} initialPhotoId={initialPhotoId} />
      {post.text && <p className="feed-caption">{post.text}</p>}
      <PostHeart key={post.id} postId={post.id} token={token} hearted={post.hearted} own={own} />
    </article>
  )
}
