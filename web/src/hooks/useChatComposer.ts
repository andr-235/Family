import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { sendChatMessage, type ChatDraft } from '../api/chat'
import { chatHistoryKey } from './useChatConnection'

export function useChatComposer(token: string) {
  const client = useQueryClient()
  const [text, setText] = useState('')
  const unconfirmedIds = useRef(new Map<string, string>())
  const send = useMutation({
    mutationFn: (draft: ChatDraft) => sendChatMessage(token, draft),
    retry: false,
    onSuccess: async (_message, draft) => {
      unconfirmedIds.current.delete(draft.text)
      await client.invalidateQueries({ queryKey: chatHistoryKey })
      setText('')
    },
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const body = text.trim()
    if (send.isPending || send.isError || !body) return
    const id = unconfirmedIds.current.get(body) ?? crypto.randomUUID()
    unconfirmedIds.current.set(body, id)
    send.mutate({ id, text: body })
  }

  return {
    text,
    setText,
    submit,
    pending: send.isPending,
    failed: send.isError,
    retry: () => {
      if (send.isError && send.variables) send.mutate(send.variables)
    },
    cancelRetry: send.reset,
  }
}
