import { api, authenticated, uuidPath } from './client'

export type PostComment = {
  id: string
  author_id: string
  text: string
  created_at: string
  reply_to_id: string | null
}

function commentPath(id: string) {
  return uuidPath('/comments', id, 'Некорректный адрес комментария')
}

export type CommentsPage = { items: PostComment[]; next_offset: number | null }

export async function getPostComments(
  token: string,
  postId: string,
  offset: number,
  signal: AbortSignal,
) {
  const { data } = await api.get<CommentsPage>('/comments', {
    params: { post_id: postId, offset },
    ...authenticated(token, signal),
  })
  return data
}

export async function createComment(
  token: string,
  postId: string,
  text: string,
  signal: AbortSignal,
  replyToId: string | null,
) {
  const { data } = await api.post<PostComment>(
    '/comments',
    {
      post_id: postId,
      text,
      reply_to_id: replyToId,
    },
    authenticated(token, signal),
  )
  return data
}

export async function markCommentsRead(token: string, throughId: string, signal: AbortSignal) {
  await api.put(`${commentPath(throughId)}/read`, undefined, authenticated(token, signal))
}

export async function updateComment(
  token: string,
  commentId: string,
  text: string,
  signal: AbortSignal,
) {
  const { data } = await api.patch<PostComment>(
    commentPath(commentId),
    { text },
    authenticated(token, signal),
  )
  return data
}

export async function deleteComment(token: string, commentId: string, signal: AbortSignal) {
  await api.delete(commentPath(commentId), authenticated(token, signal))
}
