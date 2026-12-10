import { api, authenticated } from './client'

export type ChatAttachmentRef = { type: 'photo' | 'video'; id: string }

export type ChatAttachment = ChatAttachmentRef & {
  position: number
  content_type: string
  duration_ms: number | null
  url: string
}

export type ChatPhoto = ChatAttachment & { type: 'photo' }

export type ChatMessage = {
  id: string
  author_id: string
  position: number
  text: string | null
  created_at: string
  edited_at: string | null
  attachments: ChatAttachment[]
  reply: { id: string; author_id: string; text: string | null; deleted: boolean } | null
}

export type ChatState = {
  unread_count: number
  first_unread_id: string | null
  own_read_position: number
  partner_read_position: number
}

export type ChatPage = {
  items: ChatMessage[]
  older_cursor: number | null
  newer_cursor: number | null
}

export type ChatDraft = {
  id: string
  text: string | null
  reply_to_id: string | null
  attachments: ChatAttachmentRef[]
}

export type ChatEdit = { text: string | null; attachments?: ChatAttachmentRef[] }

export function chatPhotos(message: ChatMessage): ChatPhoto[] {
  return message.attachments.filter(
    (attachment): attachment is ChatPhoto => attachment.type === 'photo',
  )
}
export type ChatCursor = { before?: number; after?: number; around?: string; limit?: number }

export async function getChatState(token: string, signal?: AbortSignal) {
  return (await api.get<ChatState>('/chat', authenticated(token, signal))).data
}

export async function getChatPage(token: string, params: ChatCursor = {}, signal?: AbortSignal) {
  return (await api.get<ChatPage>('/chat/messages', { ...authenticated(token, signal), params }))
    .data
}

export async function sendChatMessage(token: string, draft: ChatDraft) {
  return (await api.post<ChatMessage>('/chat/messages', draft, authenticated(token))).data
}

export async function markChatRead(token: string, id: string) {
  return (await api.put<ChatState>('/chat/read', { through_message_id: id }, authenticated(token)))
    .data
}

export async function updateChatMessage(token: string, id: string, patch: ChatEdit) {
  return (await api.patch<ChatMessage>('/chat/messages/' + id, patch, authenticated(token))).data
}

export async function deleteChatMessage(token: string, id: string) {
  await api.delete('/chat/messages/' + id, authenticated(token))
}
