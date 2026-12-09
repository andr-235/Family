import { useState } from 'react'
import type { Photo } from '../api/posts'

type Selection = {
  index: number
  requested: number | null
  previous: number | null
  failed: boolean
}

export function usePhotoCarousel(photos: Photo[], initialPhotoId?: string) {
  const [selection, setSelection] = useState<Selection>(() => ({
    index: Math.max(
      0,
      photos.findIndex((photo) => photo.id === initialPhotoId),
    ),
    requested: null,
    previous: null,
    failed: false,
  }))
  const { index, requested, previous, failed } = selection
  const frames = [...new Set([previous, index, requested])].flatMap((position) => {
    if (position === null) return []
    const photo = photos[position]
    return photo
      ? [
          {
            photo,
            position,
            state: position === index ? 'current' : position === requested ? 'pending' : 'previous',
          },
        ]
      : []
  })

  function move(step: number) {
    setSelection((current) => {
      const target = current.index + step
      if (current.requested !== null || target < 0 || target >= photos.length) return current
      if (target === current.previous) {
        return { index: target, requested: null, previous: current.index, failed: false }
      }
      return { ...current, requested: target, failed: false }
    })
  }

  function settle(position: number, ready: boolean) {
    setSelection((current) => {
      if (current.requested !== position) return current
      return ready
        ? { index: position, previous: current.index, requested: null, failed: false }
        : { ...current, requested: null, failed: true }
    })
  }

  return { index, frames, pending: requested !== null, failed, move, settle }
}
