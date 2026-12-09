import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { getWhatsNew, markPostsSeen } from '../api/whatsNew'
import type { WhatsNewSummary } from '../api/whatsNew'

type Result = { summary: WhatsNewSummary } | { failed: true }

export function useWhatsNew(token: string) {
  const [result, setResult] = useState<Result | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [marking, setMarking] = useState(false)
  const write = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void getWhatsNew(token, controller.signal).then((summary) => {
      if (!controller.signal.aborted) setResult({ summary })
    }).catch(() => {
      if (!controller.signal.aborted) setResult({ failed: true })
    })
    return () => controller.abort()
  }, [token, attempt])

  useEffect(() => () => write.current?.abort(), [])

  function reload() {
    setResult(null)
    setAttempt((count) => count + 1)
  }

  async function mark(postId: string) {
    if (write.current) return
    const controller = new AbortController()
    write.current = controller
    setMarking(true)
    try {
      await markPostsSeen(token, postId, controller.signal)
    } catch {
      if (!controller.signal.aborted) toast.error('Не удалось отметить новые записи.')
    } finally {
      write.current = null
      if (!controller.signal.aborted) {
        setMarking(false)
        reload()
      }
    }
  }

  return { result, reload, mark, marking }
}
