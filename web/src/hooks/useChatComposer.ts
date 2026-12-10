import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import {
  getChatPage,
  updateChatMessage,
  sendChatMessage,
  type ChatDraft,
  type ChatMessage,
} from '../api/chat'
import { HttpError } from '../api/client'
import { chatHistoryKey, chatQuoteKey } from './useChatConnection'
import { applyChatChange } from './useChatHistory'

const draftKey = (text: string, replyTo: string | null) => JSON.stringify([text, replyTo])

export function useChatComposer(token: string) {
  const client = useQueryClient()
  const [text, setText] = useState('')
  const [reply, setReply] = useState<ChatMessage | null>(null)
  const [edit, setEdit] = useState<{ id: string; text: string } | null>(null)
  const unconfirmedIds = useRef(new Map<string, string>())
  const replyId = reply?.id ?? null
  const quote = useQuery({
    queryKey: chatQuoteKey(replyId),
    enabled: replyId !== null,
    retry: false,
    refetchOnReconnect: 'always',
    queryFn: async ({ signal }) => {
      if (!replyId) return null
      try {
        const { items } = await getChatPage(token, { around: replyId, limit: 1 }, signal)
        return items[0] ?? null
      } catch (error) {
        if (error instanceof HttpError && error.status === 404) return null
        throw error
      }
    },
  })

  const send = useMutation({
    mutationFn: (draft: ChatDraft) => sendChatMessage(token, draft),
    retry: false,
    onSuccess: async (_message, draft) => {
      unconfirmedIds.current.delete(draftKey(draft.text, draft.reply_to_id))
      await client.invalidateQueries({ queryKey: chatHistoryKey })
      setText('')
      setReply(null)
    },
  })

  const save = useMutation({
    mutationFn: ({ id, text }: { id: string; text: string }) => updateChatMessage(token, id, text),
    retry: false,
    onSuccess: async (saved) => {
      await applyChatChange(client, saved.id, saved)
      setEdit(null)
    },
  })

  const pending = send.isPending || save.isPending
  const rejectedReply =
    replyId !== null &&
    send.error instanceof HttpError &&
    send.error.status === 404 &&
    send.variables?.reply_to_id === replyId
  const replyMissing = replyId !== null && (quote.data === null || rejectedReply)
  const failed = send.isError && !rejectedReply
  const canChoose = !pending && !failed

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const body = (edit?.text ?? text).trim()
    if (pending || !body) return
    if (edit) {
      save.mutate({ id: edit.id, text: body })
      return
    }
    if (send.isError || replyMissing) return
    const replyTo = replyId
    const key = draftKey(body, replyTo)
    const id = unconfirmedIds.current.get(key) ?? crypto.randomUUID()
    unconfirmedIds.current.set(key, id)
    send.mutate({ id, text: body, reply_to_id: replyTo })
  }

  return {
    text: edit?.text ?? text,
    setText: (value: string) => {
      if (edit) setEdit({ ...edit, text: value })
      else setText(value)
    },
    reply: edit ? null : (quote.data ?? reply),
    replyMissing,
    startReply: (message: ChatMessage) => {
      if (rejectedReply) send.reset()
      setEdit(null)
      setReply(message)
    },
    cancelReply: () => {
      if (rejectedReply) send.reset()
      setReply(null)
    },
    editing: edit !== null,
    startEdit: (message: ChatMessage) => {
      save.reset()
      setEdit({ id: message.id, text: message.text ?? '' })
    },
    cancelEdit: () => {
      save.reset()
      setEdit(null)
    },
    submit,
    pending,
    canChoose,
    editFailed: edit !== null && save.isError,
    failed,
    retry: () => {
      if (send.isError && send.variables) send.mutate(send.variables)
    },
    cancelRetry: send.reset,
  }
}
