import { api, authenticated } from './client'

export type ChatMessage = {
  id: string
  author_id: string
  position: number
  text: string | null
  created_at: string
  edited_at: string | null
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

export type ChatDraft = { id: string; text: string }
export type ChatCursor = { before?: number; after?: number }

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
