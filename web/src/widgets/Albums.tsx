import { ChevronLeft, FolderOpen } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../api/auth'
import type { Album } from '../api/albums'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { useAlbumPosts, useAlbums } from '../hooks/useAlbums'
import { PostCard } from './PostCard'
import './Albums.css'

type Props = { token: string; account: Account; onBack: () => void }

function AlbumPosts({ token, account, album, onBack }: Props & { album: Album }) {
  const { page, offset, previous, next, retry } = useAlbumPosts(token, album.id)

  return (
    <main>
      <PageHeader title={album.name} leading={<Back onBack={onBack} label="Назад к альбомам" />} />
      {page === null && <p role="status">Загружаем записи…</p>}
      {page === 'error' && <div className="albums-state">
        <p role="alert">Не удалось открыть альбом.</p>
        <Button onClick={retry}>Повторить</Button>
      </div>}
      {page && page !== 'error' && <>
        {page.items.map((post) => <PostCard key={post.id} post={post} token={token}
          accountId={account.id} author={post.author_id === account.id ? account.login : 'Участник семьи'} />)}
        {page.items.length === 0 && <p className="albums-state">
          {offset ? 'Других записей нет.' : 'Альбом пуст. Добавь свою запись через меню в ленте.'}
        </p>}
        <div className="albums-pages">
          {offset > 0 && <Button variant="plain" className="family-profile-link" onClick={previous}>Назад</Button>}
          {page.items.length === page.limit && <Button variant="plain" className="family-profile-link" onClick={next}>Дальше</Button>}
        </div>
      </>}
    </main>
  )
}

function Back({ onBack, label }: { onBack: () => void; label: string }) {
  return <Button variant="plain" aria-label={label} onClick={onBack}>
    <ChevronLeft size={22} aria-hidden="true" />
  </Button>
}

export function Albums({ token, account, onBack }: Props) {
  const [selected, setSelected] = useState<Album | null>(null)
  const { result, name, setName, saving, add, retry } = useAlbums(token)

  if (selected) return <AlbumPosts key={selected.id} token={token} account={account}
    album={selected} onBack={() => setSelected(null)} />

  return (
    <main>
      <PageHeader title="Альбомы" leading={<Back onBack={onBack} label="Назад в профиль" />} />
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
            <Button variant="plain" className="family-profile-link" onClick={() => {
              setSelected(album)
              window.scrollTo(0, 0)
            }}>
              <FolderOpen size={18} aria-hidden="true" /> {album.name}
            </Button>
          </li>)}
        </ul>
      </>}
    </main>
  )
}
