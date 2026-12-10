import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getChatPage, type ChatPage, type ChatCursor } from '../api/chat'
import { chatHistoryKey } from './useChatConnection'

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

export function useChatHistory(token: string, enabled: boolean) {
  const client = useQueryClient()
  const history = useQuery({
    queryKey: chatHistoryKey,
    queryFn: ({ signal }) =>
      refreshHistory(token, client.getQueryData<History>(chatHistoryKey), signal),
    enabled,
    staleTime: Infinity,
    gcTime: 0,
  })
  const paging = useMutation({
    mutationFn: (cursor: ChatCursor) => getChatPage(token, cursor),
  })

  function load(direction: 'older' | 'newer') {
    const cursor = history.data?.[direction === 'older' ? 'older_cursor' : 'newer_cursor']
    if (cursor === undefined || cursor === null || paging.isPending) return
    paging.mutate(direction === 'older' ? { before: cursor } : { after: cursor }, {
      onSuccess: async (page) => {
        await client.cancelQueries({ queryKey: chatHistoryKey })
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
        await client.invalidateQueries({ queryKey: chatHistoryKey })
      },
    })
  }

  return { history, load, paging }
}
