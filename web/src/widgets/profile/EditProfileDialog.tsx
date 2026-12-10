import { useEffect, useRef } from 'react'
import { Avatar } from '../../components/Avatar'
import { Button } from '../../components/Button'
import { useEditProfile } from '../../hooks/useEditProfile'
import '../../components/DeleteDialog.css'
import './EditProfile.css'

type Props = {
  token: string
  login: string
  name: string
  hasAvatar: boolean
  avatar?: string
  refresh: () => Promise<void>
  onClose: () => void
}

export function EditProfileDialog({
  token,
  login,
  name: initial,
  hasAvatar,
  avatar,
  refresh,
  onClose,
}: Props) {
  const panel = useRef<HTMLDialogElement>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const { name, setName, file, choose, error, busy, saveName, saveAvatar, clearAvatar } =
    useEditProfile(token, initial === login ? '' : initial, refresh)

  useEffect(() => {
    panel.current?.showModal()
  }, [])

  async function upload() {
    if (await saveAvatar()) {
      if (fileInput.current) fileInput.current.value = ''
      choose(null)
    }
  }

  async function clear() {
    if (await clearAvatar()) {
      if (fileInput.current) fileInput.current.value = ''
      choose(null)
    }
  }

  return (
    <dialog
      ref={panel}
      className="delete-dialog profile-editor"
      aria-label="Редактировать профиль"
      onClose={onClose}
      onCancel={(event) => {
        if (busy) event.preventDefault()
      }}
    >
      <h2>Редактировать профиль</h2>
      <p>Имя видно в семейной ленте. Логин для входа не меняется.</p>
      <form
        onSubmit={async (event) => {
          event.preventDefault()
          if (await saveName()) panel.current?.close()
        }}
      >
        <label>
          Имя для семьи
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={60}
            placeholder={login}
            readOnly={busy}
            autoFocus
          />
        </label>
        <Button variant="plain" type="submit" disabled={busy}>
          Сохранить имя
        </Button>
      </form>
      <section className="profile-avatar-edit" aria-label="Аватар">
        <Avatar src={avatar} size={26} />
        <label>
          Фото профиля
          <input
            type="file"
            ref={fileInput}
            accept="image/jpeg,image/png,image/webp"
            disabled={busy}
            onChange={(event) => choose(event.target.files?.[0] ?? null)}
          />
        </label>
        <div>
          <Button variant="plain" onClick={() => void upload()} disabled={busy || !file}>
            Загрузить аватар
          </Button>
          {hasAvatar && (
            <Button variant="plain" onClick={() => void clear()} disabled={busy}>
              Убрать аватар
            </Button>
          )}
        </div>
      </section>
      {error && <p role="alert">{error}</p>}
      <Button
        variant="plain"
        className="delete-cancel"
        disabled={busy}
        onClick={() => panel.current?.close()}
      >
        Готово
      </Button>
    </dialog>
  )
}
