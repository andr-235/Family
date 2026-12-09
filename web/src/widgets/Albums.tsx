import { ChevronLeft, FolderOpen, Image, Pencil, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Account } from '../api/auth'
import type { Album } from '../api/albums'
import { Button } from '../components/Button'
import { ZipDownloadButton } from '../components/ZipDownloadButton'
import { PageHeader } from '../components/PageHeader'
import { useAlbumPosts, useAlbums } from '../hooks/useAlbums'
import { usePostPhoto } from '../hooks/usePostPhoto'
import { AlbumContentsDialog } from './AlbumContentsDialog'
import { PostCard } from './PostCard'
import './Albums.css'

type Props = { token: string; account: Account; onBack: () => void; initialAlbumId?: string }

type AlbumPostsProps = Props & {
  album: Album
  saving: boolean
  onRename: (name: string) => Promise<boolean>
  onRemove: () => Promise<boolean>
  onRefresh: () => void
}

function AlbumPosts({ token, account, album, onBack, initialAlbumId, saving, onRename, onRemove, onRefresh }: AlbumPostsProps) {
  const { page, previous, next, retry } = useAlbumPosts(token, album.id)
  const [action, setAction] = useState<'rename' | 'delete' | 'cover' | 'add' | null>(null)

  return (
    <main>
      <PageHeader title={album.name} leading={<Back onBack={onBack} label={initialAlbumId ? 'Назад в ленту' : 'Назад к альбомам'} />} />
      <div className="album-tools">
        <ZipDownloadButton token={token} albumId={album.id} />
        <Button variant="plain" className="family-profile-link" onClick={() => setAction('add')}>
          <Plus size={16} aria-hidden="true" /> Добавить записи
        </Button>
        <Button variant="plain" className="family-profile-link" onClick={() => setAction('cover')}>
          <Image size={16} aria-hidden="true" /> Обложка
        </Button>
        <Button variant="plain" className="family-profile-link" onClick={() => setAction('rename')}>
          <Pencil size={16} aria-hidden="true" /> Переименовать
        </Button>
        <Button variant="plain" className="family-profile-link" onClick={() => setAction('delete')}>
          <Trash2 size={16} aria-hidden="true" /> Удалить альбом
        </Button>
      </div>
      {(action === 'add' || action === 'cover') && <AlbumContentsDialog mode={action}
        token={token} albumId={album.id} onClose={() => setAction(null)}
        onSaved={() => { onRefresh(); if (action === 'add') retry() }} />}
      {(action === 'rename' || action === 'delete') && <AlbumAction action={action} album={album} saving={saving}
        onClose={() => setAction(null)} onSave={action === 'rename' ? onRename : onRemove} />}
      {page === null && <p role="status">Загружаем записи…</p>}
      {page === 'error' && <div className="albums-state">
        <p role="alert">Не удалось открыть альбом.</p>
        <Button onClick={retry}>Повторить</Button>
      </div>}
      {page && page !== 'error' && <>
        {page.items.map((post) => <PostCard key={post.id} post={post} token={token}
          accountId={account.id} author={post.author_id === account.id ? account.login : 'Участник семьи'} />)}
        {page.items.length === 0 && <p className="albums-state">
          {typeof page.previous_offset === 'number' ? 'Других записей нет.' : 'Альбом пуст. Добавь свои записи кнопкой выше.'}
        </p>}
        <div className="albums-pages">
          {typeof page.previous_offset === 'number' && <Button variant="plain" className="family-profile-link" onClick={previous}>Назад</Button>}
          {typeof page.next_offset === 'number' && <Button variant="plain" className="family-profile-link" onClick={next}>Дальше</Button>}
        </div>
      </>}
    </main>
  )
}

function AlbumAction({ action, album, saving, onClose, onSave }: {
  action: 'rename' | 'delete'
  album: Album
  saving: boolean
  onClose: () => void
  onSave: (name: string) => Promise<boolean>
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [name, setName] = useState(album.name)
  const deleting = action === 'delete'
  const title = deleting ? 'Удалить альбом?' : 'Переименовать альбом'
  const trimmed = name.trim()
  const blocked = saving || (!deleting && (!trimmed || trimmed === album.name))

  useEffect(() => { dialog.current?.showModal() }, [])

  async function submit() {
    if (!blocked && await onSave(trimmed)) dialog.current?.close()
  }

  return (
    <dialog ref={dialog} className="post-delete-dialog album-dialog album-action" aria-label={title}
      onClose={onClose} onCancel={(event) => { if (saving) event.preventDefault() }}>
      <h2>{title}</h2>
      <form onSubmit={(event) => { event.preventDefault(); void submit() }}>
        {deleting ? <p>Альбом «{album.name}» исчезнет у обоих. Записи и фотографии останутся.</p> : (
          <label>
            Новое название
            <input maxLength={80} required value={name} readOnly={saving}
              onChange={(event) => setName(event.target.value)} />
          </label>
        )}
        <Button variant="plain" className="post-delete-cancel" disabled={saving}
          onClick={() => dialog.current?.close()} autoFocus={deleting}>Отмена</Button>
        <Button variant="plain" type="submit" className={deleting ? 'post-delete-confirm' : 'album-dialog-save'}
          disabled={blocked}>{saving ? 'Сохраняем…' : deleting ? 'Удалить альбом' : 'Сохранить'}</Button>
      </form>
    </dialog>
  )
}

function AlbumCover({ token, cover }: { token: string; cover: NonNullable<Album['cover']> }) {
  const { frame, photo } = usePostPhoto<HTMLSpanElement>(token, cover.post_id, cover.photo_id, 'preview')

  return (
    <span ref={frame} className="album-cover" aria-hidden="true">
      {photo && 'url' in photo ? <img src={photo.url} alt="" draggable={false} />
        : <FolderOpen size={25} />}
    </span>
  )
}

function Back({ onBack, label }: { onBack: () => void; label: string }) {
  return <Button variant="plain" aria-label={label} onClick={onBack}>
    <ChevronLeft size={22} aria-hidden="true" />
  </Button>
}

export function Albums({ token, account, onBack, initialAlbumId }: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(initialAlbumId ?? null)
  const { result, name, setName, saving, add, rename, remove, refresh, retry } = useAlbums(token)
  const selected = Array.isArray(result) ? result.find((album) => album.id === selectedId) : undefined

  if (selected) return <AlbumPosts key={selected.id} token={token} account={account}
    album={selected} initialAlbumId={initialAlbumId} saving={saving} onRefresh={refresh}
    onBack={initialAlbumId ? onBack : () => setSelectedId(null)}
    onRename={(title) => rename(selected.id, title)} onRemove={() => remove(selected.id)} />

  return (
    <main>
      <PageHeader title="Альбомы" leading={<Back onBack={onBack} label={initialAlbumId ? 'Назад в ленту' : 'Назад в профиль'} />} />
      {result === null && <p role="status">Загружаем альбомы…</p>}
      {result === 'error' && <div className="albums-state">
        <p role="alert">Не удалось загрузить альбомы.</p>
        <Button onClick={retry}>Повторить</Button>
      </div>}
      {Array.isArray(result) && <>
        <form className="albums-create" onSubmit={(event) => {
          event.preventDefault()
          void add()
        }}>
          <label>
            Название альбома
            <input value={name} onChange={(event) => setName(event.target.value)} maxLength={80}
              placeholder="Например, поездка на море" required readOnly={saving} />
          </label>
          <Button type="submit" disabled={saving || !name.trim()}>{saving ? 'Создаём…' : 'Создать альбом'}</Button>
        </form>
        {result.length === 0 && <p className="albums-state">Пока нет альбомов.</p>}
        <ul className="albums-list">
          {result.map((album) => <li key={album.id}>
            <Button variant="plain" className="family-profile-link album-tile" onClick={() => {
              setSelectedId(album.id)
              window.scrollTo(0, 0)
            }}>
              {album.cover
                ? <AlbumCover key={album.cover.photo_id} token={token} cover={album.cover} />
                : <span className="album-cover" aria-hidden="true"><FolderOpen size={25} /></span>}
              <span className="album-title">{album.name}</span>
            </Button>
          </li>)}
        </ul>
      </>}
    </main>
  )
}
