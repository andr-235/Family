import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { createComment, deleteComment, getPostComments, markCommentsRead, updateComment } from '../api/posts'
import type { PostComment } from '../api/posts'

export function usePostComments(token: string, postId: string, unreadId: string | null, initiallyOpen = false) {
  const [open, setOpen] = useState(initiallyOpen)
  const [seenId, setSeenId] = useState<string | null>(null)
  const unread = Boolean(unreadId && seenId !== unreadId)
  const [items, setItems] = useState<PostComment[] | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [draft, setDraft] = useState('')
  const [replyToId, setReplyToId] = useState<string | null>(null)
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const request = useRef<AbortController | null>(null)
  const mutating = useRef(false)

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    request.current = controller
    const { signal } = controller
    void getPostComments(token, postId, signal).then(async (next) => {
      if (signal.aborted) return
      setItems(next)
      const last = next.at(-1)
      if (last) {
        try {
          await markCommentsRead(token, postId, last.id, signal)
        } catch {
          return // Keep the dot if saving the read state failed.
        }
      }
      if (!signal.aborted) setSeenId(unreadId)
    }).catch(() => {
      if (!signal.aborted) setError('Не удалось загрузить комментарии.')
    })
    return () => {
      request.current = null
      controller.abort()
    }
  }, [open, token, postId, attempt, unreadId])

  function retry() {
    setItems(null)
    setError('')
    setAttempt((value) => value + 1)
  }

  function toggle() {
    if (mutating.current) return
    setItems(null)
    setError('')
    setEditing(null)
    setOpen(!open)
  }

  async function mutate(action: (signal: AbortSignal) => Promise<void>, message: string) {
    const signal = request.current?.signal
    if (!signal || mutating.current) return
    mutating.current = true
    setBusy(true)
    try {
      await action(signal)
    } catch (reason) {
      if (!signal.aborted) {
        toast.error(message)
        if (reason instanceof HttpError && reason.status === 404) retry()
      }
    } finally {
      mutating.current = false
      if (request.current) setBusy(false)
    }
  }

  async function publish() {
    const text = draft.trim()
    if (!text || (replyToId && !items?.some((item) => item.id === replyToId))) return
    await mutate(async (signal) => {
      const comment = await createComment(token, postId, text, signal, replyToId)
      if (signal.aborted) return
      setItems((current) => [...(current ?? []), comment])
      setDraft('')
      setReplyToId(null)
    }, 'Не удалось отправить комментарий.')
  }

  async function saveEdit() {
    const text = editing?.text.trim()
    if (!editing || !text) return
    const { id } = editing
    await mutate(async (signal) => {
      const updated = await updateComment(token, postId, id, text, signal)
      if (signal.aborted) return
      setItems((current) => current?.map((item) => item.id === id ? updated : item) ?? null)
      setEditing(null)
    }, 'Не удалось сохранить комментарий.')
  }

  async function remove(commentId: string) {
    await mutate(async (signal) => {
      await deleteComment(token, postId, commentId, signal)
      if (!signal.aborted) setItems((current) => current?.filter((item) => item.id !== commentId) ?? null)
    }, 'Не удалось удалить комментарий.')
  }

  return { open, items, error, draft, setDraft, busy, editing, setEditing, replyToId, setReplyToId, saveEdit, toggle, retry, publish, remove, unread }
}
