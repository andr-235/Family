import { api, authenticated, uuidPath } from './client'
import type { Album } from './albums'
import type { LikeType } from './likes'
import type { OffsetPage } from './pagination'

export type Photo = {
  id: string
  position: number
  url: string
  sha256: string | null
  content_type: string
}
export type PostVideo = {
  id: string
  url: string
  content_type: string
  size_bytes: number
  duration_ms: number
}
export type Post = {
  id: string
  album?: Album
  author_id: string
  text: string | null
  event_date: string | null
  created_at: string
  updated_at: string | null
  attachments: Attachment[]
  like: LikeType | null
  pinned: boolean
  is_favorite: boolean
  is_new?: boolean
  unread_comment_id: string | null
}

export type PostDetail = Post & { album_id: string | null; comment_ids: string[] }

type AttachmentRef = { type: 'photo' | 'video'; id: string }
type Attachment = { type: 'photo'; photo: Photo } | { type: 'video'; video: PostVideo }
export function postPhotos(post: Post): Photo[] {
  return post.attachments.flatMap((item) => (item.type === 'photo' ? [item.photo] : []))
}

export function postVideo(post: Post): PostVideo | null {
  return post.attachments.find((item) => item.type === 'video')?.video ?? null
}

function attachmentRefs(photoIds: string[], videoId?: string): AttachmentRef[] {
  return [
    ...photoIds.map((id) => ({ type: 'photo' as const, id })),
    ...(videoId ? [{ type: 'video' as const, id: videoId }] : []),
  ]
}

type FeedPage = (OffsetPage<Post> | { items: Post[]; next_cursor: string | null }) & {
  albums_by_post?: Record<string, Album>
}

function postPath(postId: string) {
  return uuidPath('/posts', postId, 'Некорректный адрес записи')
}

export async function getPosts(
  token: string,
  offset: number | null,
  signal: AbortSignal,
  { cursor, day }: { cursor?: string | null; day?: string } = {},
) {
  const { data } = await api.get<FeedPage>('/posts', {
    params: {
      offset: offset ?? undefined,
      day,
      pagination: cursor === undefined ? undefined : 'cursor',
      cursor: cursor ?? undefined,
    },
    ...authenticated(token, signal),
  })
  const albums = data.albums_by_post
  return {
    items: albums ? data.items.map((post) => ({ ...post, album: albums[post.id] })) : data.items,
    next: 'next_cursor' in data ? data.next_cursor : data.next_offset,
  }
}

export async function getPost(token: string, postId: string, signal: AbortSignal) {
  const { data } = await api.get<PostDetail>(postPath(postId), authenticated(token, signal))
  return data
}

export async function createPost(
  token: string,
  text: string,
  photoIds: string[],
  signal: AbortSignal,
  eventDate?: string,
  videoId?: string,
) {
  await api.post(
    '/posts',
    {
      text,
      event_date: eventDate || undefined,
      attachments: attachmentRefs(photoIds, videoId),
    },
    authenticated(token, signal),
  )
}

export async function updatePost(
  token: string,
  postId: string,
  text: string | undefined,
  photoIds: string[] | undefined,
  signal: AbortSignal,
  eventDate?: string,
  videoId?: string,
) {
  const { data } = await api.patch<Post>(
    postPath(postId),
    {
      text,
      event_date: eventDate === '' ? null : eventDate,
      attachments: photoIds === undefined ? undefined : attachmentRefs(photoIds, videoId),
    },
    authenticated(token, signal),
  )
  return data
}

export async function updatePostAlbum(
  token: string,
  postId: string,
  albumId: string | null,
  signal: AbortSignal,
) {
  const { data } = await api.patch<PostDetail>(
    postPath(postId),
    { album_id: albumId },
    authenticated(token, signal),
  )
  return data.album_id
}

export async function setPostPin(
  token: string,
  postId: string,
  enabled: boolean,
  signal: AbortSignal,
) {
  await api.put(`${postPath(postId)}/pin`, { enabled }, authenticated(token, signal))
}

export async function deletePost(token: string, postId: string, signal: AbortSignal) {
  await api.delete(postPath(postId), authenticated(token, signal))
}

export async function markPostsSeen(token: string, postId: string, signal: AbortSignal) {
  await api.put('/me/posts-seen', { through_post_id: postId }, authenticated(token, signal))
}
