import type { ReactNode } from 'react'
import type { Post } from '../api/posts'
import { useHouseholdProfiles } from '../hooks/useHouseholdProfiles'
import { PostCaption } from '../components/PostCaption'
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
  feedPreview?: boolean
}

const eventDate = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeZone: 'UTC' })

export function PostCard({ post, token, author, accountId, label, actions, initialPhotoId, commentsInitiallyOpen, feedPreview }: Props) {
  const own = post.author_id === accountId
  const household = useHouseholdProfiles()
  const profile = household?.profiles.find((item) => item.id === post.author_id)
  return (
    <article className="feed-post" aria-label="Запись" data-post-id={post.id}>
      {label}
      <PostMeta author={profile?.display_name ?? author} avatar={household?.avatarFor(profile?.avatar_revision)}
        createdAt={post.created_at} actions={actions} />
      {feedPreview && post.event_date && (
        <p className="post-event-date">
          Дата события: <time dateTime={post.event_date}>{eventDate.format(new Date(post.event_date))}</time>
        </p>
      )}
      <PostPhotoCarousel postId={post.id} photos={post.photos} token={token} initialPhotoId={initialPhotoId} />
      {post.video && <PostVideoPlayer key={post.video.id} postId={post.id} video={post.video} token={token} />}
      {post.text && (feedPreview
        ? <PostCaption key={post.text} text={post.text} />
        : <p className="feed-caption">{post.text}</p>)}
      <PostHeart key={post.id} postId={post.id} token={token} hearted={post.hearted} own={own} />
      <PostComments postId={post.id} token={token} accountId={accountId} unreadId={post.unread_comment_id} initiallyOpen={commentsInitiallyOpen} />
    </article>
  )
}
