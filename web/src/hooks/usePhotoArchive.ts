import { useLayoutEffect, useRef, useState } from 'react'
import { getPhotoZip } from '../api/photos'
import { postPhotos, type Photo, type Post } from '../api/posts'
import { usePostPages } from './usePostPages'
import { useZipDownload } from './useZipDownload'

type Selection = { postId: string; photoId: string }
type Entry = { post: Post; photo: Photo; position: number; count: number }
export const maxSelected = 20
const monthLabel = new Intl.DateTimeFormat('ru', { month: 'long', year: 'numeric' })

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

export function usePhotoArchive(token: string) {
  const [month, setMonth] = useState('')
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

  function openPhoto(postId: string, photoId: string, button: HTMLButtonElement) {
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

  return {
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
    togglePhoto,
    openPhoto,
  }
}
