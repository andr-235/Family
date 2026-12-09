import { Image, Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../../api/auth'
import type { Album } from '../../api/albums'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { useZipDownload } from '../../hooks/useZipDownload'
import { PostCard } from '../posts/PostCard'
import { AlbumAction } from './AlbumAction'
import { OffsetPagination } from '../../components/OffsetPagination'
import { AlbumCoverDialog } from './AlbumCoverDialog'
import { useAlbumPosts } from '../../hooks/useAlbums'

type ScreenProps = { token: string; account: Account; onBack: () => void; initialAlbumId?: string }

type AlbumPostsProps = ScreenProps & {
  album: Album
  saving: boolean
  onRename: (name: string) => Promise<boolean>
  onRemove: () => Promise<boolean>
  onRefresh: () => void
}

export function AlbumPosts({
  token,
  account,
  album,
  onBack,
  initialAlbumId,
  saving,
  onRename,
  onRemove,
  onRefresh,
}: AlbumPostsProps) {
  const { page, goTo, retry } = useAlbumPosts(token, album.id)
  const { downloadAlbum, downloading } = useZipDownload()
  const [action, setAction] = useState<'rename' | 'delete' | 'cover' | null>(null)
  const tools = [
    { action: 'cover', label: 'Обложка', Icon: Image },
    { action: 'rename', label: 'Переименовать', Icon: Pencil },
    { action: 'delete', label: 'Удалить альбом', Icon: Trash2 },
  ] as const

  function openPage(offset: number) {
    if (goTo(offset)) window.scrollTo(0, 0)
  }

  return (
    <main>
      <PageHeader
        title={album.name}
        back={{ label: initialAlbumId ? 'Назад в ленту' : 'Назад к альбомам', onClick: onBack }}
      />
      <div className="album-tools">
        <Button
          variant="plain"
          className="family-profile-link"
          aria-busy={downloading}
          disabled={downloading}
          onClick={() => void downloadAlbum(token, album.id)}
        >
          <span>{downloading ? 'Готовим ZIP…' : 'Скачать фото альбома (ZIP)'}</span>
        </Button>
        {tools.map(({ action, label, Icon }) => (
          <Button
            key={action}
            variant="plain"
            className="family-profile-link"
            onClick={() => setAction(action)}
          >
            <Icon size={16} aria-hidden="true" /> {label}
          </Button>
        ))}
      </div>
      {action === 'cover' && (
        <AlbumCoverDialog
          token={token}
          albumId={album.id}
          onClose={() => setAction(null)}
          onSaved={onRefresh}
        />
      )}
      {(action === 'rename' || action === 'delete') && (
        <AlbumAction
          action={action}
          album={album}
          saving={saving}
          onClose={() => setAction(null)}
          onSave={action === 'rename' ? onRename : onRemove}
        />
      )}
      {page === null && <p role="status">Загружаем записи…</p>}
      {page === 'error' && (
        <div className="albums-state">
          <p role="alert">Не удалось открыть альбом.</p>
          <Button onClick={retry}>Повторить</Button>
        </div>
      )}
      {page && page !== 'error' && (
        <>
          {page.items.map((post) => (
            <PostCard key={post.id} post={post} token={token} account={account} />
          ))}
          {page.items.length === 0 && (
            <p className="albums-state">
              {typeof page.previous_offset === 'number'
                ? 'Других записей нет.'
                : 'Альбом пуст. Добавь запись через её меню в ленте.'}
            </p>
          )}
          <OffsetPagination
            previous={page.previous_offset}
            next={page.next_offset}
            buttonClassName="family-profile-link"
            onPage={openPage}
          />
        </>
      )}
    </main>
  )
}
