import { Download } from 'lucide-react'
import type { Account } from '../../api/auth'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { maxSelected, usePhotoArchive } from '../../hooks/usePhotoArchive'
import { PostDetailScreen } from '../posts/PostDetailScreen'
import { ArchiveGrid } from './ArchiveGrid'
import { ArchiveMonthFilter } from './ArchiveMonthFilter'
import './PhotoArchive.css'

type Props = { token: string; account: Account; onBack: () => void }

export function PhotoArchive({ token, account, onBack }: Props) {
  const archive = usePhotoArchive(token)
  const {
    month,
    setMonth,
    selectedPhotos,
    setSelectedPhotos,
    downloading,
    downloadPhotos,
    status,
    hasMore,
    showMore,
    retry,
    replacePost,
    selection,
    setSelection,
    profileBack,
    months,
  } = archive

  return (
    <>
      <main hidden={selection !== null}>
        <PageHeader
          title="Фотоархив"
          back={{ label: 'Назад в профиль', onClick: onBack, ref: profileBack }}
        />
        <ArchiveMonthFilter key={month} month={month} onChange={setMonth} />
        <div className="archive-selection">
          {selectedPhotos ? (
            <>
              <span role="status">
                Выбрано: {selectedPhotos.size} из {maxSelected}
              </span>
              <Button
                variant="plain"
                className="family-profile-link"
                onClick={() => setSelectedPhotos(null)}
                disabled={downloading}
              >
                Отменить выбор
              </Button>
              <Button
                onClick={downloadPhotos}
                disabled={!selectedPhotos.size || downloading}
                aria-busy={downloading}
              >
                <Download size={18} aria-hidden="true" />{' '}
                {downloading ? 'Готовим ZIP…' : 'Скачать ZIP'}
              </Button>
            </>
          ) : (
            <Button
              variant="plain"
              className="family-profile-link"
              onClick={() => setSelectedPhotos(new Map())}
            >
              Выбрать фото
            </Button>
          )}
        </div>
        <ArchiveGrid token={token} archive={archive} />
        <div className="archive-state" aria-busy={status === 'loading'}>
          {status === 'loading' && <p role="status">Загружаем фотоархив…</p>}
          {status === 'error' && (
            <>
              <p role="alert">Не удалось загрузить фотоархив.</p>
              <Button onClick={retry}>Повторить</Button>
            </>
          )}
          {status === 'ready' && !hasMore && months.size === 0 && (
            <p>
              {month
                ? 'За этот месяц фотографий нет.'
                : 'Здесь появятся фотографии из семейной ленты.'}
            </p>
          )}
          {status === 'ready' && hasMore && (
            <>
              {months.size === 0 && <p>На этой странице нет фотографий.</p>}
              <Button onClick={showMore}>Смотреть более ранние записи</Button>
            </>
          )}
        </div>
      </main>
      {selection && (
        <PostDetailScreen
          key={selection.postId}
          token={token}
          account={account}
          postId={selection.postId}
          photoId={selection.photoId}
          onBack={() => setSelection(null)}
          onRefresh={replacePost}
        />
      )}
    </>
  )
}
