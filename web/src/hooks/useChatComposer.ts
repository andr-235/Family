import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import {
  chatPhotos,
  getChatPage,
  updateChatMessage,
  sendChatMessage,
  type ChatDraft,
  type ChatEdit,
  type ChatMessage,
} from '../api/chat'
import { HttpError } from '../api/client'
import { chatHistoryKey, chatQuoteKey } from './useChatConnection'
import { applyChatChange } from './useChatHistory'
import { useChatPhotos } from './useChatPhotos'

const unavailablePhotos = (error: unknown) =>
  error instanceof HttpError && error.status === 404 ? error.unavailablePhotoIds : []

const draftKey = ({ text, reply_to_id, attachments }: Omit<ChatDraft, 'id'>) =>
  JSON.stringify([text, reply_to_id, attachments.map(({ id }) => id)])

export function useChatComposer(token: string) {
  const client = useQueryClient()
  const [text, setText] = useState('')
  const [reply, setReply] = useState<ChatMessage | null>(null)
  const [edit, setEdit] = useState<{
    id: string
    text: string
    hasVideo: boolean
    photoIds: string[]
  } | null>(null)
  const draftPhotos = useChatPhotos(token)
  const editPhotos = useChatPhotos(token)
  const media = edit ? editPhotos : draftPhotos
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
      unconfirmedIds.current.delete(draftKey(draft))
      draftPhotos.reset([], false)
      await client.invalidateQueries({ queryKey: chatHistoryKey })
      setText('')
      setReply(null)
    },
    onError: (error, draft) => {
      const unavailable = unavailablePhotos(error)
      if (unavailable.length) {
        draftPhotos.markUnavailable(unavailable)
        unconfirmedIds.current.delete(draftKey(draft))
      } else if (
        draft.reply_to_id &&
        draft.attachments.length &&
        error instanceof HttpError &&
        error.status === 404
      ) {
        void quote.refetch()
      }
    },
  })

  const save = useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: ChatEdit }) =>
      updateChatMessage(token, id, patch),
    retry: false,
    onSuccess: async (saved) => {
      await applyChatChange(client, saved.id, saved)
      editPhotos.reset([], false)
      setEdit(null)
    },
    onError: (error) => editPhotos.markUnavailable(unavailablePhotos(error)),
  })

  const pending = send.isPending || save.isPending
  const rejectedPhotos = unavailablePhotos(send.error).length > 0
  const rejectedReply =
    !rejectedPhotos &&
    replyId !== null &&
    send.error instanceof HttpError &&
    send.error.status === 404 &&
    send.variables?.reply_to_id === replyId &&
    (send.variables.attachments.length === 0 || quote.data === null)
  const replyMissing = replyId !== null && (quote.data === null || rejectedReply)
  const failed = send.isError && !rejectedReply && !rejectedPhotos
  const canChoose = !pending && !failed
  const body = (edit?.text ?? text).trim() || null
  const canSubmit =
    !pending &&
    media.photos.every((row) => 'stored' in row || row.uploaded) &&
    Boolean(body || media.photos.length || edit?.hasVideo) &&
    (edit !== null || (!failed && !replyMissing))

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canSubmit) return
    const attachments = media.attachments()
    if (!attachments) return
    if (edit) {
      const photosChanged =
        attachments.length !== edit.photoIds.length ||
        attachments.some(({ id }, index) => id !== edit.photoIds[index])
      save.mutate({
        id: edit.id,
        patch: { text: body, ...(!edit.hasVideo && photosChanged ? { attachments } : {}) },
      })
      return
    }
    const draft = { text: body, reply_to_id: replyId, attachments }
    const key = draftKey(draft)
    const id = unconfirmedIds.current.get(key) ?? crypto.randomUUID()
    unconfirmedIds.current.set(key, id)
    send.mutate({ ...draft, id })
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
      editPhotos.reset()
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
      const hasVideo = message.attachments.some(({ type }) => type === 'video')
      const photos = chatPhotos(message)
      editPhotos.reset(photos)
      setEdit({
        id: message.id,
        text: message.text ?? '',
        hasVideo,
        photoIds: photos.map(({ id }) => id),
      })
    },
    cancelEdit: () => {
      save.reset()
      editPhotos.reset()
      setEdit(null)
    },
    submit,
    pending,
    canChoose,
    canSubmit,
    media,
    photoPickerDisabled: pending || failed || Boolean(edit?.hasVideo),
    editFailed: edit !== null && save.isError,
    failed,
    retry: () => {
      if (send.isError && send.variables) send.mutate(send.variables)
    },
    cancelRetry: send.reset,
  }
}
