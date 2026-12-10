import type { ReactNode } from 'react'
import type { Account } from '../../api/auth'
import { postPhotos, postVideo, type Post } from '../../api/posts'
import { useHouseholdProfiles } from '../../hooks/useHouseholdProfiles'
import { PostCaption } from '../../components/PostCaption'
import { PostLike } from './PostLike'
import { PostMeta } from '../../components/PostMeta'
import { PostPhotoCarousel } from './media/PostPhotoCarousel'
import { InlineVideoPlayer } from '../../components/InlineVideoPlayer'
import { PostComments } from './comments/PostComments'

type Props = {
  post: Post
  token: string
  account: Pick<Account, 'id' | 'login'>
  label?: ReactNode
  actions?: ReactNode
  initialPhotoId?: string
  commentsInitiallyOpen?: boolean
  feedPreview?: boolean
}

const eventDate = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeZone: 'UTC' })

export function PostCard({
  post,
  token,
  account,
  label,
  actions,
  initialPhotoId,
  commentsInitiallyOpen,
  feedPreview,
}: Props) {
  const photos = postPhotos(post)
  const video = postVideo(post)
  const own = post.author_id === account.id
  const household = useHouseholdProfiles()
  const profile = household?.profiles.find((item) => item.id === post.author_id)
  return (
    <article className="feed-post" aria-label="Запись" data-post-id={post.id}>
      {label}
      <PostMeta
        author={profile?.display_name ?? (own ? account.login : 'Участник семьи')}
        avatar={household?.avatarFor(profile?.avatar_revision)}
        createdAt={post.created_at}
        actions={actions}
      />
      {feedPreview && post.event_date && (
        <p className="post-event-date">
          Дата события:{' '}
          <time dateTime={post.event_date}>{eventDate.format(new Date(post.event_date))}</time>
        </p>
      )}
      <PostPhotoCarousel
        key={photos.map(({ id }) => id).join(',')}
        photos={photos}
        token={token}
        initialPhotoId={initialPhotoId}
      />
      {video && (
        <InlineVideoPlayer key={video.id} video={video} token={token} label="Видео в записи" />
      )}
      {post.text &&
        (feedPreview ? (
          <PostCaption key={post.text} text={post.text} />
        ) : (
          <p className="feed-caption">{post.text}</p>
        ))}
      <PostLike key={post.id} postId={post.id} token={token} like={post.like} own={own} />
      <PostComments
        postId={post.id}
        token={token}
        accountId={account.id}
        unreadId={post.unread_comment_id}
        initiallyOpen={commentsInitiallyOpen}
      />
    </article>
  )
}
