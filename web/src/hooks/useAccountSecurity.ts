import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { HttpError } from '../api/client'
import { changePassword, listSessions, revokeOtherSessions } from '../api/security'
import type { ActiveSession } from '../api/security'

type Action = 'password' | 'sessions'
type Notice = { action: Action; error: boolean; message: string }

export function useAccountSecurity(token: string) {
  const [sessions, setSessions] = useState<ActiveSession[]>([])
  const [load, setLoad] = useState<'loading' | 'ready' | 'error'>('loading')
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState<Action | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const pending = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void listSessions(token, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return
        setSessions(result)
        setLoad('ready')
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoad('error')
      })
    return () => controller.abort()
  }, [token, attempt])

  useEffect(() => () => pending.current?.abort(), [])

  function retry() {
    setLoad('loading')
    setAttempt((value) => value + 1)
  }

  async function run(action: Action, request: (signal: AbortSignal) => Promise<void>) {
    if (pending.current) return false
    const controller = new AbortController()
    pending.current = controller
    setBusy(action)
    setNotice(null)
    try {
      await request(controller.signal)
      if (controller.signal.aborted) return false
      setNotice({
        action,
        error: false,
        message:
          action === 'password'
            ? 'Пароль изменён. Другие сеансы завершены.'
            : 'Другие сеансы завершены. Этот остался активным.',
      })
      retry()
      return true
    } catch (reason) {
      if (controller.signal.aborted) return false
      const status = reason instanceof HttpError ? reason.status : undefined
      setNotice({
        action,
        error: true,
        message:
          status === 401
            ? 'Этот сеанс уже завершён. Войди снова.'
            : status === 403 && action === 'password'
              ? 'Текущий пароль неверен.'
              : action === 'password'
                ? 'Не удалось изменить пароль.'
                : 'Не удалось завершить другие сеансы.',
      })
      return false
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(null)
    }
  }

  async function submitPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const currentPassword = String(values.get('current_password') ?? '')
    const newPassword = String(values.get('new_password') ?? '')
    if (!currentPassword.trim() || !newPassword.trim()) {
      setNotice({ action: 'password', error: true, message: 'Заполни оба поля пароля.' })
      return
    }
    if (newPassword !== values.get('confirm_password')) {
      setNotice({ action: 'password', error: true, message: 'Новые пароли не совпадают.' })
      return
    }
    if (
      await run('password', (signal) => changePassword(token, currentPassword, newPassword, signal))
    )
      form.reset()
  }

  return {
    sessions,
    load,
    busy,
    notice,
    retry,
    submitPassword,
    leaveOtherSessions: () => run('sessions', (signal) => revokeOtherSessions(token, signal)),
  }
}
