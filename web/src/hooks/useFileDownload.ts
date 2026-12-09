import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'

export function useFileDownload() {
  const request = useRef<AbortController | null>(null)
  const [downloading, setDownloading] = useState(false)
  useEffect(() => () => request.current?.abort(), [])

  async function download(
    load: (signal: AbortSignal) => Promise<Blob>,
    filename: string | ((file: Blob) => string),
    errorMessage: (error: unknown) => string,
  ) {
    if (request.current) return
    const controller = new AbortController()
    request.current = controller
    setDownloading(true)
    try {
      const file = await load(controller.signal)
      if (controller.signal.aborted) return
      const name = typeof filename === 'string' ? filename : filename(file)
      const url = URL.createObjectURL(file)
      const link = document.createElement('a')
      link.href = url
      link.download = name
      document.body.append(link)
      try {
        link.click()
      } finally {
        link.remove()
        window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
      }
    } catch (error) {
      if (!controller.signal.aborted) toast.error(errorMessage(error))
    } finally {
      request.current = null
      if (!controller.signal.aborted) setDownloading(false)
    }
  }

  return { download, downloading }
}
