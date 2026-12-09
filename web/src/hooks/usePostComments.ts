import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import {
  createComment,
  deleteComment,
  getPostComments,
  markCommentsRead,
  updateComment,
} from '../api/comments'
import type { CommentsPage, PostComment } from '../api/comments'

async function markPageRead(
  token: string,
  page: CommentsPage,
  unreadId: string | null,
  signal: AbortSignal,
) {
  const last = page.items.at(-1)
  if (last) {
    try {
      await markCommentsRead(token, last.id, signal)
    } catch {
      return false
    }
  }
  return (
    !signal.aborted &&
    (page.next_offset === null || page.items.some((item) => item.id === unreadId))
  )
}

export function usePostComments(
  token: string,
  postId: string,
  unreadId: string | null,
  initiallyOpen = false,
) {
  const [open, setOpen] = useState(initiallyOpen)
  const [seenId, setSeenId] = useState<string | null>(null)
  const unread = Boolean(unreadId && seenId !== unreadId)
  const [items, setItems] = useState<PostComment[] | null>(null)
  const [error, setError] = useState('')
  const [pageError, setPageError] = useState('')
  const [nextOffset, setNextOffset] = useState<number | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  const loadingPage = useRef(false)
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
    void getPostComments(token, postId, 0, signal)
      .then(async (page) => {
        if (signal.aborted) return
        setItems(page.items)
        setNextOffset(page.next_offset)
        setPageError('')
        setLoadingMore(false)
        loadingPage.current = false
        if (await markPageRead(token, page, unreadId, signal)) setSeenId(unreadId)
      })
      .catch(() => {
        if (!signal.aborted) setError('Не удалось загрузить комментарии.')
      })
    return () => {
      request.current = null
      controller.abort()
    }
  }, [open, token, postId, attempt, unreadId])

  async function loadMore() {
    const signal = request.current?.signal
    if (!signal || nextOffset === null || loadingPage.current || mutating.current) return
    loadingPage.current = true
    setLoadingMore(true)
    setPageError('')
    try {
      const page = await getPostComments(token, postId, nextOffset, signal)
      if (signal.aborted) return
      setItems((current) => {
        const comments = new Map(current?.map((item) => [item.id, item]))
        for (const item of page.items) comments.set(item.id, item)
        return Array.from(comments.values())
      })
      setNextOffset(page.next_offset)
      if (await markPageRead(token, page, unreadId, signal)) setSeenId(unreadId)
    } catch {
      if (!signal.aborted) setPageError('Не удалось загрузить следующие комментарии.')
    } finally {
      if (!signal.aborted) {
        loadingPage.current = false
        setLoadingMore(false)
      }
    }
  }

  function retry() {
    setItems(null)
    setNextOffset(null)
    setError('')
    setAttempt((value) => value + 1)
  }

  function toggle() {
    if (mutating.current || loadingPage.current) return
    setItems(null)
    setNextOffset(null)
    setError('')
    setEditing(null)
    setOpen(!open)
  }

  async function mutate(action: (signal: AbortSignal) => Promise<void>, message: string) {
    const signal = request.current?.signal
    if (!signal || mutating.current || loadingPage.current) return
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
      if (nextOffset === null) setItems((current) => [...(current ?? []), comment])
      else toast.success('Комментарий отправлен.')
      setDraft('')
      setReplyToId(null)
    }, 'Не удалось отправить комментарий.')
  }

  async function saveEdit() {
    const text = editing?.text.trim()
    if (!editing || !text) return
    const { id } = editing
    await mutate(async (signal) => {
      const updated = await updateComment(token, id, text, signal)
      if (signal.aborted) return
      setItems((current) => current?.map((item) => (item.id === id ? updated : item)) ?? null)
      setEditing(null)
    }, 'Не удалось сохранить комментарий.')
  }

  async function remove(commentId: string) {
    await mutate(async (signal) => {
      await deleteComment(token, commentId, signal)
      if (signal.aborted) return
      if (nextOffset !== null) retry()
      else setItems((current) => current?.filter((item) => item.id !== commentId) ?? null)
    }, 'Не удалось удалить комментарий.')
  }

  return {
    open,
    items,
    error,
    draft,
    setDraft,
    busy: busy || loadingMore,
    editing,
    setEditing,
    replyToId,
    setReplyToId,
    saveEdit,
    toggle,
    retry,
    publish,
    remove,
    unread,
    hasMore: nextOffset !== null,
    loadingMore,
    loadMore,
    pageError,
  }
}
