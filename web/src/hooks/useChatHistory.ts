import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { getChatPage, type ChatPage, type ChatCursor, type ChatMessage } from '../api/chat'
import { chatHistoryKey, chatQuoteKey } from './useChatConnection'

type History = ChatPage & { after: number }

async function refreshHistory(token: string, previous: History | undefined, signal: AbortSignal) {
  if (!previous?.items.length) {
    const page = await getChatPage(token, {}, signal)
    return { ...page, after: (page.items[0]?.position ?? 1) - 1 }
  }

  const after = previous.after
  const through = previous.items.at(-1)?.position ?? after
  const first = await getChatPage(token, { after }, signal)
  const items = [...first.items]
  let newer = first.newer_cursor
  // Re-read the loaded interval so edits and deletions are not missed.
  while (newer !== null && newer <= through) {
    const page = await getChatPage(token, { after: newer }, signal)
    items.push(...page.items)
    newer = page.newer_cursor
  }
  return { items, after, older_cursor: first.older_cursor, newer_cursor: newer }
}

export async function applyChatChange(client: QueryClient, id: string, saved: ChatMessage | null) {
  await Promise.all([
    client.cancelQueries({ queryKey: chatHistoryKey }),
    client.cancelQueries({ queryKey: chatQuoteKey(id) }),
  ])
  client.setQueryData<History>(chatHistoryKey, (current) => {
    if (!current) return current
    return {
      ...current,
      items: current.items.flatMap((row) => {
        if (row.id === id) return saved ? [saved] : []
        if (row.reply?.id !== id) return [row]
        const text = saved?.text ?? null
        const excerpt = text === null ? null : Array.from(text)
        return [
          {
            ...row,
            reply: {
              ...row.reply,
              text: excerpt && excerpt.length > 120 ? excerpt.slice(0, 119).join('') + '…' : text,
              deleted: saved === null,
            },
          },
        ]
      }),
    }
  })
  client.setQueryData(chatQuoteKey(id), saved)
  void client.invalidateQueries({ queryKey: chatHistoryKey })
}

type PageRequest = { query: ChatCursor; signal: AbortSignal; apply: (page: ChatPage) => void }

export function useChatHistory(token: string, enabled: boolean) {
  const client = useQueryClient()
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])
  const history = useQuery({
    queryKey: chatHistoryKey,
    queryFn: ({ signal }) =>
      refreshHistory(token, client.getQueryData<History>(chatHistoryKey), signal),
    enabled,
    staleTime: Infinity,
    gcTime: 0,
  })
  const paging = useMutation({
    mutationFn: async ({ query, signal, apply }: PageRequest) => {
      const page = await getChatPage(token, query, signal)
      if (signal.aborted) return
      await client.cancelQueries({ queryKey: chatHistoryKey })
      if (!signal.aborted) apply(page)
    },
    onSettled: (_page, _error, { signal }) => {
      if (request.current?.signal === signal) request.current = null
    },
  })

  function startPage(query: ChatCursor, apply: (page: ChatPage) => void) {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    paging.mutate({ query, signal: controller.signal, apply })
  }

  function load(direction: 'older' | 'newer') {
    const cursor = history.data?.[direction === 'older' ? 'older_cursor' : 'newer_cursor']
    if (cursor == null || request.current || paging.isPending) return
    startPage(direction === 'older' ? { before: cursor } : { after: cursor }, (page) => {
      client.setQueryData<History>(chatHistoryKey, (current) => {
        if (!current) return current
        const byId = new Map([...page.items, ...current.items].map((row) => [row.id, row]))
        const items = [...byId.values()].sort((a, b) => a.position - b.position)
        return {
          items,
          after: direction === 'older' ? (items[0]?.position ?? 1) - 1 : current.after,
          older_cursor: direction === 'older' ? page.older_cursor : current.older_cursor,
          newer_cursor: direction === 'newer' ? page.newer_cursor : current.newer_cursor,
        }
      })
      void client.invalidateQueries({ queryKey: chatHistoryKey })
    })
  }

  function jump(id: string, reveal: (id: string) => void) {
    startPage({ around: id }, (page) => {
      reveal(id)
      client.setQueryData<History>(chatHistoryKey, {
        ...page,
        after: (page.items[0]?.position ?? 1) - 1,
      })
    })
  }

  return { history, load, jump, paging }
}
