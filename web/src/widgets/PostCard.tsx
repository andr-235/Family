import type { ReactNode } from 'react'
import type { Post } from '../api/posts'
import { PostMeta } from '../components/PostMeta'
import { PostPhotoCarousel } from '../components/PostPhotoCarousel'

type Props = { post: Post; token: string; author: string; actions?: ReactNode }

export function PostCard({ post, token, author, actions }: Props) {
  return (
    <article className="feed-post" aria-label="Запись">
      <PostMeta author={author} createdAt={post.created_at} actions={actions} />
      <PostPhotoCarousel postId={post.id} photos={post.photos} token={token} />
      {post.text && <p className="feed-caption">{post.text}</p>}
    </article>
  )
}
