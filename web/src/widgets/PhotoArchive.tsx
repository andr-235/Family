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

function groupPhotos(posts: Post[]) {
  const months = new Map<string, { label: string; entries: Entry[] }>()
  for (const post of posts) {
    if (!post.photos.length) continue
    const date = new Date(post.created_at)
    const key = `${date.getFullYear()}-${date.getMonth() + 1}`
    const month = months.get(key) ?? { label: monthLabel.format(date), entries: [] }
    post.photos.forEach((photo, position) => month.entries.push({ post, photo, position }))
    months.set(key, month)
  }
  return months
}

export function PhotoArchive({ token, account, onBack }: Props) {
  const { posts, status, hasMore, showMore, retry, replacePost } = usePostPages(token)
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
                    label={`Открыть запись от ${photoDate.format(new Date(post.created_at))}, фото ${position + 1} из ${post.photos.length}`}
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
