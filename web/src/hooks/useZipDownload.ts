import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { HttpError } from '../api/client'

export function useZipDownload() {
  const request = useRef<AbortController | null>(null)
  const [downloading, setDownloading] = useState(false)
  useEffect(() => () => request.current?.abort(), [])

  async function download(load: (signal: AbortSignal) => Promise<Blob>, filename: string, notFound?: string) {
    if (request.current) return
    const controller = new AbortController()
    request.current = controller
    setDownloading(true)
    try {
      const file = await load(controller.signal)
      if (controller.signal.aborted) return
      const url = URL.createObjectURL(file)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.append(link)
      try {
        link.click()
      } finally {
        link.remove()
        window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        const status = error instanceof HttpError ? error.status : undefined
        toast.error(status === 413 ? 'Слишком много записей или файлов для одного ZIP.'
          : status === 429 ? 'Другой архив ещё скачивается. Попробуй чуть позже.'
          : status === 404 && notFound ? notFound
          : 'Не удалось скачать ZIP.')
      }
    } finally {
      request.current = null
      if (!controller.signal.aborted) setDownloading(false)
    }
  }

  return { download, downloading }
}
