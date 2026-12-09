import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { getPostPhotoZip } from '../api/posts'

export function usePostZip() {
  const request = useRef<AbortController | null>(null)
  const [downloading, setDownloading] = useState(false)
  useEffect(() => () => request.current?.abort(), [])

  async function download(token: string, postId: string) {
    if (request.current) return
    const controller = new AbortController()
    request.current = controller
    setDownloading(true)
    try {
      const file = await getPostPhotoZip(token, postId, controller.signal)
      if (controller.signal.aborted) return
      const url = URL.createObjectURL(file)
      const link = document.createElement('a')
      link.href = url
      link.download = `family-${postId}.zip`
      document.body.append(link)
      try {
        link.click()
      } finally {
        link.remove()
        window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
      }
    } catch {
      if (!controller.signal.aborted) toast.error('Не удалось скачать фотографии.')
    } finally {
      request.current = null
      if (!controller.signal.aborted) setDownloading(false)
    }
  }

  return { download, downloading }
}
