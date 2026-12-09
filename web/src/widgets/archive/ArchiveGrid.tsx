import type { Post } from '../../api/posts'
import { maxSelected, type usePhotoArchive } from '../../hooks/usePhotoArchive'
import { ArchivePhoto } from './ArchivePhoto'

type Props = {
  token: string
  archive: Pick<
    ReturnType<typeof usePhotoArchive>,
    'months' | 'selectedPhotos' | 'downloading' | 'togglePhoto' | 'openPhoto'
  >
}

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

export function ArchiveGrid({ token, archive }: Props) {
  const { months, selectedPhotos, downloading, togglePhoto, openPhoto } = archive

  return (
    <>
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
                        : openPhoto(post.id, photo.id, button)
                    }
                  />
                </li>
              )
            })}
          </ul>
        </section>
      ))}
    </>
  )
}
