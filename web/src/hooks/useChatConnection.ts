import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { getChatState } from '../api/chat'

export const chatStateKey = ['chat', 'state'] as const
export const chatHistoryKey = ['chat', 'history'] as const
export const chatQuoteKey = (id: string | null) => ['chat', 'quote', id] as const

export function useChatConnection(token: string) {
  const client = useQueryClient()
  const state = useQuery({
    queryKey: chatStateKey,
    queryFn: ({ signal }) => getChatState(token, signal),
    staleTime: Infinity,
    refetchOnReconnect: 'always',
  })

  useEffect(() => {
    const url = new URL('/api/v1/chat/ws', window.location.origin)
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
    let disposed = false
    let socket: WebSocket
    let timer: number | undefined
    let delay = 400
    let pending = false
    let syncing = false

    async function sync() {
      pending = true
      if (syncing) return
      syncing = true
      try {
        while (pending && !disposed) {
          pending = false
          // Do not discard a signal received during an in-flight HTTP refresh.
          await client.cancelQueries({ queryKey: ['chat'] })
          if (!disposed) await client.invalidateQueries({ queryKey: ['chat'] })
        }
      } finally {
        syncing = false
      }
    }

    function connect() {
      socket = new WebSocket(url)
      socket.onopen = () => socket.send(JSON.stringify({ type: 'auth', token }))
      socket.onmessage = ({ data }: MessageEvent<unknown>) => {
        if (typeof data !== 'string') return
        try {
          const message = JSON.parse(data)
          if (message?.type !== 'chat.changed') return
        } catch {
          return
        }
        delay = 400
        void sync()
      }
      socket.onclose = ({ code }) => {
        if (disposed || code === 1008) return
        timer = window.setTimeout(connect, delay)
        delay = Math.min(delay * 2, 10_000)
      }
    }

    connect()
    return () => {
      disposed = true
      window.clearTimeout(timer)
      socket.onopen = socket.onmessage = socket.onclose = null
      socket.close()
    }
  }, [client, token])

  return state
}
