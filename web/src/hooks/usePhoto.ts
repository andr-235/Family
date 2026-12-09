import { useEffect, useMemo, useRef, useState } from 'react'
import { getPhoto } from '../api/photos'

type PhotoResult = { url: string; extension: string } | { failed: true }
type PhotoVariant = 'original' | 'preview' | 'display'

export function usePhoto<T extends HTMLElement = HTMLDivElement>(
  token: string,
  photoId: string,
  variant: PhotoVariant = 'original',
) {
  const frame = useRef<T>(null)
  const request = useMemo(() => ({ token, photoId, variant }), [token, photoId, variant])
  const [loaded, setLoaded] = useState<{ request: typeof request; result: PhotoResult } | null>(
    null,
  )
  const photo = loaded?.request === request ? loaded.result : null

  useEffect(() => {
    const target = frame.current
    if (!target) return
    const { token, photoId, variant } = request
    const controller = new AbortController()
    let url: string | undefined
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting || controller.signal.aborted) return
        observer.disconnect()
        void getPhoto(token, photoId, controller.signal, variant)
          .then(async (blob) => {
            if (controller.signal.aborted) return
            url = URL.createObjectURL(blob)
            const image = new Image()
            image.src = url
            await image.decode()
            if (controller.signal.aborted) return
            setLoaded({ request, result: { url, extension: blob.type.slice('image/'.length) } })
          })
          .catch(() => {
            if (controller.signal.aborted) return
            if (url) URL.revokeObjectURL(url)
            url = undefined
            setLoaded({ request, result: { failed: true } })
          })
      },
      { rootMargin: '220px' },
    )
    observer.observe(target)

    return () => {
      observer.disconnect()
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [request])

  return { frame, photo }
}
