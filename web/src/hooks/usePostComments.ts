import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'
import { createComment, deleteComment, getPostComments } from '../api/posts'
import type { PostComment } from '../api/posts'

export function usePostComments(token: string, postId: string) {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<PostComment[] | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const request = useRef<AbortController | null>(null)
  const mutating = useRef(false)

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    request.current = controller
    const { signal } = controller
    void getPostComments(token, postId, signal).then((next) => {
      if (!signal.aborted) setItems(next)
    }).catch(() => {
      if (!signal.aborted) setError('Не удалось загрузить комментарии.')
    })
    return () => {
      request.current = null
      controller.abort()
    }
  }, [open, token, postId, attempt])

  function retry() {
    setItems(null)
    setError('')
    setAttempt((value) => value + 1)
  }

  function toggle() {
    if (mutating.current) return
    setItems(null)
    setError('')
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
      if (!signal.aborted) setBusy(false)
    }
  }

  async function publish() {
    const text = draft.trim()
    if (!text) return
    await mutate(async (signal) => {
      const comment = await createComment(token, postId, text, signal)
      if (signal.aborted) return
      setItems((current) => [...(current ?? []), comment])
      setDraft('')
    }, 'Не удалось отправить комментарий.')
  }

  async function remove(commentId: string) {
    await mutate(async (signal) => {
      await deleteComment(token, postId, commentId, signal)
      if (!signal.aborted) setItems((current) => current?.filter((item) => item.id !== commentId) ?? null)
    }, 'Не удалось удалить комментарий.')
  }

  return { open, items, error, draft, setDraft, busy, toggle, retry, publish, remove }
}
