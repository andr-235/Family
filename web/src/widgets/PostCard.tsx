import type { ReactNode } from 'react'
import type { Post } from '../api/posts'
import { useHouseholdProfiles } from '../hooks/useHouseholdProfiles'
import { PostHeart } from '../components/PostHeart'
import { PostMeta } from '../components/PostMeta'
import { PostPhotoCarousel } from '../components/PostPhotoCarousel'
import { PostVideoPlayer } from '../components/PostVideoPlayer'
import { PostComments } from './PostComments'

type Props = {
  post: Post
  token: string
  author: string
  accountId: string
  label?: ReactNode
  actions?: ReactNode
  initialPhotoId?: string
  commentsInitiallyOpen?: boolean
}

export function PostCard({ post, token, author, accountId, label, actions, initialPhotoId, commentsInitiallyOpen }: Props) {
  const own = post.author_id === accountId
  const household = useHouseholdProfiles()
  const profile = household?.profiles.find((item) => item.id === post.author_id)
  return (
    <article className="feed-post" aria-label="Запись">
      {label}
      <PostMeta author={profile?.display_name ?? author} avatar={household?.avatarFor(profile?.avatar_revision)}
        createdAt={post.created_at} actions={actions} />
      <PostPhotoCarousel postId={post.id} photos={post.photos} token={token} initialPhotoId={initialPhotoId} />
      {post.video && <PostVideoPlayer key={post.video.id} postId={post.id} video={post.video} token={token} />}
      {post.text && <p className="feed-caption">{post.text}</p>}
      <PostHeart key={post.id} postId={post.id} token={token} hearted={post.hearted} own={own} />
      <PostComments postId={post.id} token={token} accountId={accountId} unreadId={post.unread_comment_id} initiallyOpen={commentsInitiallyOpen} />
    </article>
  )
}
