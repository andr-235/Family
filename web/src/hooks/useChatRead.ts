import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef } from 'react'
import { markChatRead, type ChatMessage, type ChatState } from '../api/chat'
import { chatStateKey } from './useChatConnection'

export function useChatRead(
  token: string,
  accountId: string,
  state: ChatState | undefined,
  stateUpdatedAt: number,
  messages: ChatMessage[],
) {
  const client = useQueryClient()
  const seen = useRef(new Set<string>())
  const inFlight = useRef(false)
  const confirmed = useRef(0)
  const failedAt = useRef<number | undefined>(undefined)
  const mark = useMutation({
    mutationFn: (id: string) => markChatRead(token, id),
    retry: 1,
    onSettled: () => {
      inFlight.current = false
    },
    onSuccess: async (state) => {
      confirmed.current = Math.max(confirmed.current, state.own_read_position)
      failedAt.current = undefined
      await client.invalidateQueries({ queryKey: chatStateKey })
    },
    onError: () => {
      // Wait for a fresh server snapshot before another burst of retries.
      failedAt.current = client.getQueryState(chatStateKey)?.dataUpdatedAt ?? stateUpdatedAt
    },
  })

  return (visible: string[]) => {
    if (!state?.first_unread_id) return
    const unreadIndex = messages.findIndex((row) => row.id === state.first_unread_id)
    if (unreadIndex < 0) return
    const unread = messages
      .slice(unreadIndex)
      .filter((row) => row.author_id !== accountId && row.position > state.own_read_position)
    for (const id of visible) seen.current.add(id)

    let through: ChatMessage | undefined
    for (const row of unread) {
      if (!seen.current.has(row.id)) break
      through = row
    }
    if (
      !through ||
      through.position <= confirmed.current ||
      inFlight.current ||
      (failedAt.current !== undefined && stateUpdatedAt <= failedAt.current)
    )
      return
    inFlight.current = true
    mark.mutate(through.id)
  }
}
