import { useEffect, useRef, useState } from 'react'
import { HttpError } from '../api/client'
import { removeAvatar, setDisplayName, uploadAvatar } from '../api/profiles'

const maxAvatarBytes = 2 * 1024 * 1024

export function useEditProfile(token: string, initialName: string, refresh: () => Promise<void>) {
  const [name, setName] = useState(initialName)
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const pending = useRef<AbortController | null>(null)
  useEffect(() => () => pending.current?.abort(), [])

  function choose(candidate: File | null) {
    if (candidate && candidate.size > maxAvatarBytes) {
      setFile(null)
      setError('Выбери фото до 2 МиБ.')
      return
    }
    setError('')
    setFile(candidate)
  }

  async function mutate(action: (signal: AbortSignal) => Promise<void>) {
    if (pending.current) return false
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    setError('')
    try {
      await action(controller.signal)
      if (controller.signal.aborted) return false
      await refresh()
      return !controller.signal.aborted
    } catch (reason) {
      if (!controller.signal.aborted) {
        const status = reason instanceof HttpError ? reason.status : undefined
        setError(
          status === 415
            ? 'Выбери обычное изображение JPEG, PNG или WebP.'
            : status === 413
              ? 'Выбери фото до 2 МиБ.'
              : status === 422
                ? 'Проверь имя: до 60 символов без переносов строк.'
                : 'Не удалось сохранить изменения. Попробуй ещё раз.',
        )
      }
      return false
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return {
    name,
    setName,
    file,
    choose,
    error,
    busy,
    saveName: () => mutate((signal) => setDisplayName(token, name.trim() || null, signal)),
    saveAvatar: () =>
      file ? mutate((signal) => uploadAvatar(token, file, signal)) : Promise.resolve(false),
    clearAvatar: () => mutate((signal) => removeAvatar(token, signal)),
  }
}
