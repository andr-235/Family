import { FolderOpen } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../../api/auth'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { AlbumCover } from './AlbumCover'
import { AlbumPosts } from './AlbumPosts'
import { useAlbums } from '../../hooks/useAlbums'
import './Albums.css'

type Props = { token: string; account: Account; onBack: () => void; initialAlbumId?: string }

export function Albums({ token, account, onBack, initialAlbumId }: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(initialAlbumId ?? null)
  const { result, name, setName, saving, add, rename, remove, refresh, retry } = useAlbums(token)
  const selected = Array.isArray(result)
    ? result.find((album) => album.id === selectedId)
    : undefined

  return selected ? (
    <AlbumPosts
      key={selected.id}
      token={token}
      account={account}
      album={selected}
      initialAlbumId={initialAlbumId}
      saving={saving}
      onRefresh={refresh}
      onBack={initialAlbumId ? onBack : () => setSelectedId(null)}
      onRename={(title) => rename(selected.id, title)}
      onRemove={() => remove(selected.id)}
    />
  ) : (
    <main>
      <PageHeader
        title="Альбомы"
        back={{ label: initialAlbumId ? 'Назад в ленту' : 'Назад в профиль', onClick: onBack }}
      />
      {result === null && <p role="status">Загружаем альбомы…</p>}
      {result === 'error' && (
        <div className="albums-state">
          <p role="alert">Не удалось загрузить альбомы.</p>
          <Button onClick={retry}>Повторить</Button>
        </div>
      )}
      {Array.isArray(result) && (
        <>
          <form
            className="albums-create"
            onSubmit={(event) => {
              event.preventDefault()
              void add()
            }}
          >
            <label>
              Название альбома
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={80}
                placeholder="Например, поездка на море"
                required
                readOnly={saving}
              />
            </label>
            <Button type="submit" disabled={saving || !name.trim()}>
              {saving ? 'Создаём…' : 'Создать альбом'}
            </Button>
          </form>
          {result.length === 0 && <p className="albums-state">Пока нет альбомов.</p>}
          <ul className="albums-list">
            {result.map((album) => (
              <li key={album.id}>
                <Button
                  variant="plain"
                  className="family-profile-link album-tile"
                  onClick={() => {
                    setSelectedId(album.id)
                    window.scrollTo(0, 0)
                  }}
                >
                  {album.cover ? (
                    <AlbumCover
                      key={album.cover.photo_id}
                      token={token}
                      photoId={album.cover.photo_id}
                      showPlaceholder
                    />
                  ) : (
                    <span className="album-cover" aria-hidden="true">
                      <FolderOpen size={25} />
                    </span>
                  )}
                  <span className="album-title">{album.name}</span>
                </Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </main>
  )
}
