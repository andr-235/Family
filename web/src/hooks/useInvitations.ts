import { useEffect, useRef, useState } from 'react'
import { HttpError } from '../api/client'
import { acceptInvitation, issueInvitation } from '../api/invitations'
import type { Invitation } from '../api/invitations'

export function useIssueInvitation(token: string, onAlreadyJoined?: () => void) {
  const [invitation, setInvitation] = useState<Invitation | null>(null)
  const [error, setError] = useState('')
  const [copyStatus, setCopyStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const request = useRef<AbortController | null>(null)

  useEffect(() => () => request.current?.abort(), [])

  useEffect(() => {
    if (!invitation) return
    const delay = Math.max(0, Date.parse(invitation.expires_at) - Date.now())
    const timer = window.setTimeout(() => {
      setInvitation(null)
      setCopyStatus('')
      setError('Срок ссылки истёк. Создай новое приглашение.')
    }, delay)
    return () => window.clearTimeout(timer)
  }, [invitation])

  async function issue() {
    if (request.current || invitation) return
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setError('')
    try {
      const result = await issueInvitation(token, controller.signal)
      if (!controller.signal.aborted) setInvitation(result)
    } catch (reason) {
      if (controller.signal.aborted) return
      const status = reason instanceof HttpError ? reason.status : undefined
      setError(
        status === 409
          ? 'Второй участник уже присоединился.'
          : status === 401 || status === 403
            ? 'Приглашение может создать только вошедший владелец.'
            : 'Не удалось создать приглашение. Попробуй ещё раз.',
      )
      if (status === 409) onAlreadyJoined?.()
    } finally {
      request.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  async function copy() {
    if (!invitation) return
    if (Date.parse(invitation.expires_at) <= Date.now()) {
      setInvitation(null)
      setCopyStatus('')
      setError('Срок ссылки истёк. Создай новое приглашение.')
      return
    }

    try {
      await navigator.clipboard.writeText(invitation.invite_url)
      setCopyStatus('Ссылка скопирована.')
    } catch {
      setCopyStatus('Открой «Показать ссылку» и скопируй её вручную.')
    }
  }

  return { invitation, error, copyStatus, busy, issue, copy }
}

export function useAcceptInvitation(token: string, onAccepted: () => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [invalid, setInvalid] = useState(!token)
  const request = useRef<AbortController | null>(null)

  useEffect(() => () => request.current?.abort(), [])

  async function accept(login: string, password: string) {
    if (invalid || request.current) return
    if (!login.trim() || !password.trim()) {
      setError('Заполни логин и пароль.')
      return
    }

    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setError('')
    try {
      await acceptInvitation(token, login.trim(), password, controller.signal)
      if (!controller.signal.aborted) onAccepted()
    } catch (reason) {
      if (controller.signal.aborted) return
      const status = reason instanceof HttpError ? reason.status : undefined
      if (status === 400) {
        setInvalid(true)
        setError(
          'Ссылка недействительна, уже использована или просрочена. Попроси владельца прислать новую.',
        )
      } else if (status === 409) {
        setError('Логин или место участника уже заняты.')
      } else if (status === 422) {
        setError('Проверь логин и пароль и попробуй снова.')
      } else {
        setError('Не удалось создать аккаунт. Попробуй ещё раз.')
      }
    } finally {
      request.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return { busy, error, invalid, accept }
}
