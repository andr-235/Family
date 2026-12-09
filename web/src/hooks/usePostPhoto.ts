import { useEffect, useRef, useState } from 'react'
import { getPostPhoto } from '../api/posts'

export function usePostPhoto<T extends HTMLElement = HTMLDivElement>(token: string, postId: string, photoId: string) {
  const frame = useRef<T>(null)
  const [photo, setPhoto] = useState<{ url: string; extension: string } | { failed: true } | null>(null)

  useEffect(() => {
    const target = frame.current
    if (!target) return
    const controller = new AbortController()
    let url: string | undefined
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting || controller.signal.aborted) return
      observer.disconnect()
      void getPostPhoto(token, postId, photoId, controller.signal).then(async (blob) => {
        if (controller.signal.aborted) return
        url = URL.createObjectURL(blob)
        const image = new Image()
        image.src = url
        await image.decode()
        if (controller.signal.aborted) return
        setPhoto({ url, extension: blob.type.slice('image/'.length) })
      }).catch(() => {
        if (!controller.signal.aborted) setPhoto({ failed: true })
      })
    }, { rootMargin: '220px' })
    observer.observe(target)

    return () => {
      observer.disconnect()
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [token, postId, photoId])

  return { frame, photo }
}
