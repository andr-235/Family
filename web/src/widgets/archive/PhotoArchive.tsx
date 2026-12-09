import { getPhotoZip } from '../../api/photos'
import { Download } from 'lucide-react'
import { useLayoutEffect, useRef, useState } from 'react'
import type { Account } from '../../api/auth'
import { postPhotos, type Photo, type Post } from '../../api/posts'
import { ArchivePhoto } from './ArchivePhoto'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { usePostPages } from '../../hooks/usePostPages'
import { useZipDownload } from '../../hooks/useZipDownload'
import { PostDetailScreen } from '../posts/PostDetailScreen'
import './PhotoArchive.css'

type Props = { token: string; account: Account; onBack: () => void }
type Selection = { postId: string; photoId: string }
type Entry = { post: Post; photo: Photo; position: number; count: number }
const maxSelected = 20
const monthLabel = new Intl.DateTimeFormat('ru', { month: 'long', year: 'numeric' })
const photoDate = new Intl.DateTimeFormat('ru', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'UTC',
})
const eventDate = new Intl.DateTimeFormat('ru', { dateStyle: 'medium' })

function archiveDate(post: Post) {
  return post.event_date
    ? eventDate.format(new Date(`${post.event_date}T12:00:00`))
    : photoDate.format(new Date(post.created_at))
}

function groupPhotos(posts: Post[]) {
  const months = new Map<string, { label: string; entries: Entry[] }>()
  const seen = new Set<string>()
  for (const post of posts) {
    const day = post.event_date ?? post.created_at.slice(0, 10)
    const key = day.slice(0, 7)
    const month = months.get(key) ?? {
      label: monthLabel.format(new Date(`${day}T12:00:00`)),
      entries: [],
    }
    const photos = postPhotos(post)
    photos.forEach((photo, position) => {
      if (photo.sha256 && seen.has(photo.sha256)) return
      if (photo.sha256) seen.add(photo.sha256)
      month.entries.push({ post, photo, position, count: photos.length })
    })
    if (month.entries.length) months.set(key, month)
  }
  return months
}

export function PhotoArchive({ token, account, onBack }: Props) {
  const [month, onMonth] = useState('')
  const [selectedPhotos, setSelectedPhotos] = useState<Map<string, string> | null>(null)
  const { download, downloading } = useZipDownload()
  const { posts, status, hasMore, showMore, retry, replacePost } = usePostPages(token, {
    archive: true,
    archiveMonth: month,
  })
  const [selection, setSelection] = useState<Selection | null>(null)
  const returnTo = useRef<{ top: number; button: HTMLButtonElement } | null>(null)
  const profileBack = useRef<HTMLButtonElement>(null)
  const months = groupPhotos(posts)

  useLayoutEffect(() => {
    if (selection || !returnTo.current) return
    const { top, button } = returnTo.current
    returnTo.current = null
    window.scrollTo(0, top)
    const focusTarget = button.isConnected ? button : profileBack.current
    focusTarget?.focus({ preventScroll: true })
  }, [selection])

  function open(postId: string, photoId: string, button: HTMLButtonElement) {
    returnTo.current = { top: window.scrollY, button }
    setSelection({ postId, photoId })
    window.scrollTo(0, 0)
  }

  function togglePhoto(key: string, id: string) {
    setSelectedPhotos((current) => {
      if (!current) return current
      const next = new Map(current)
      if (next.has(key)) next.delete(key)
      else if (next.size < maxSelected) next.set(key, id)
      return next
    })
  }

  function downloadPhotos() {
    if (!selectedPhotos?.size) return
    const photoIds = [...selectedPhotos.values()]
    void download(
      (signal) => getPhotoZip(token, { photo_ids: photoIds }, signal),
      'family-selected-photos.zip',
      'Одно из выбранных фото больше недоступно. Сбрось выбор и попробуй снова.',
    )
  }

  return (
    <>
      <main hidden={selection !== null}>
        <PageHeader
          title="Фотоархив"
          back={{ label: 'Назад в профиль', onClick: onBack, ref: profileBack }}
        />
        <form
          key={month}
          className="archive-month-filter"
          onSubmit={(event) => {
            event.preventDefault()
            const value = new FormData(event.currentTarget).get('month')
            if (
              typeof value === 'string' &&
              /^[0-9]{4}-(0[1-9]|1[0-2])$/.test(value) &&
              !value.startsWith('0000-')
            )
              onMonth(value)
          }}
        >
          <label>
            Месяц архива{' '}
            <input
              type="month"
              name="month"
              defaultValue={month}
              min="0001-01"
              max="9999-12"
              required
            />
          </label>
          <Button variant="plain" className="family-profile-link" type="submit">
            Показать
          </Button>
          {month && (
            <Button variant="plain" className="family-profile-link" onClick={() => onMonth('')}>
              Все даты
            </Button>
          )}
        </form>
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
        {[...months].map(([key, { label, entries }]) => (
          <section className="archive-month" key={key} aria-labelledby={`archive-month-${key}`}>
            <h2 id={`archive-month-${key}`}>{label}</h2>
            <ul className="archive-grid">
              {entries.map(({ post, photo, position, count }) => {
                const key = photo.sha256 || photo.id
                const selected = selectedPhotos?.has(key)
                const subject = `фото ${position + 1} из ${count}, запись от ${archiveDate(post)}`
                return (
                  <li key={photo.id}>
                    <ArchivePhoto
                      token={token}
                      photoId={photo.id}
                      label={selectedPhotos ? subject : `Открыть ${subject}`}
                      selected={selected}
                      disabled={downloading || (selectedPhotos?.size === maxSelected && !selected)}
                      onOpen={(button) =>
                        selectedPhotos
                          ? togglePhoto(key, photo.id)
                          : open(post.id, photo.id, button)
                      }
                    />
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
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
