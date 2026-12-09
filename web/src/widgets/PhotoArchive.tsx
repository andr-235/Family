import { ChevronLeft } from 'lucide-react'
import { useLayoutEffect, useRef, useState } from 'react'
import type { Account } from '../api/auth'
import type { Photo, Post } from '../api/posts'
import { ArchivePhoto } from '../components/ArchivePhoto'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { usePostPages } from '../hooks/usePostPages'
import { ArchivedPost } from './ArchivedPost'
import './PhotoArchive.css'

type Props = { token: string; account: Account; onBack: () => void }
type Selection = { postId: string; photoId: string }
type Entry = { post: Post; photo: Photo; position: number }
const monthLabel = new Intl.DateTimeFormat('ru', { month: 'long', year: 'numeric' })
const photoDate = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeStyle: 'short' })
const eventDate = new Intl.DateTimeFormat('ru', { dateStyle: 'medium' })

function archiveDate(post: Post) {
  return post.event_date ? eventDate.format(new Date(`${post.event_date}T12:00:00`))
    : photoDate.format(new Date(post.created_at))
}

function groupPhotos(posts: Post[]) {
  const months = new Map<string, { label: string; entries: Entry[] }>()
  const seen = new Set<string>()
  for (const post of posts) {
    const day = post.event_date ?? post.created_at.slice(0, 10)
    const key = day.slice(0, 7)
    const month = months.get(key) ?? { label: monthLabel.format(new Date(`${day}T12:00:00`)), entries: [] }
    post.photos.forEach((photo, position) => {
      if (photo.sha256 && seen.has(photo.sha256)) return
      if (photo.sha256) seen.add(photo.sha256)
      month.entries.push({ post, photo, position })
    })
    if (month.entries.length) months.set(key, month)
  }
  return months
}

export function PhotoArchive({ token, account, onBack }: Props) {
  const { posts, status, hasMore, showMore, retry, replacePost } = usePostPages(token, { archive: true })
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

  return (
    <>
      <main hidden={selection !== null}>
        <PageHeader title="Фотоархив" leading={
          <Button ref={profileBack} variant="plain" aria-label="Назад в профиль" onClick={onBack}>
            <ChevronLeft size={22} aria-hidden="true" />
          </Button>
        } />
        {[...months].map(([key, { label, entries }]) => (
          <section className="archive-month" key={key} aria-labelledby={`archive-month-${key}`}>
            <h2 id={`archive-month-${key}`}>{label}</h2>
            <ul className="archive-grid">
              {entries.map(({ post, photo, position }) => (
                <li key={photo.id}>
                  <ArchivePhoto token={token} postId={post.id} photoId={photo.id}
                    label={`Открыть запись от ${archiveDate(post)}, фото ${position + 1} из ${post.photos.length}`}
                    onOpen={(button) => open(post.id, photo.id, button)} />
                </li>
              ))}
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
            <p>Здесь появятся фотографии из семейной ленты.</p>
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
        <ArchivedPost key={selection.postId} token={token} account={account}
          postId={selection.postId} photoId={selection.photoId}
          onBack={() => setSelection(null)} onRefresh={replacePost} />
      )}
    </>
  )
}
