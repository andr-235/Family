import { useEffect, useLayoutEffect, useRef } from 'react'
import type { ChatMessage } from '../api/chat'

type Anchor = { id: string; top: number }
type Options = {
  messages: ChatMessage[]
  ready: boolean
  firstUnread: string | null
  onVisible: (visible: string[]) => void
  onPage: (direction: 'older' | 'newer') => void
}

function rows(box: HTMLElement) {
  return Array.from(box.querySelectorAll<HTMLElement>('[data-chat-message]'))
}

function restore(box: HTMLElement, anchor: Anchor) {
  const row = rows(box).find((element) => element.dataset.chatMessage === anchor.id)
  if (row)
    box.scrollTop += row.getBoundingClientRect().top - box.getBoundingClientRect().top - anchor.top
}

export function useChatViewport({ messages, ready, firstUnread, onVisible, onPage }: Options) {
  const ref = useRef<HTMLDivElement>(null)
  const started = useRef(false)
  const anchor = useRef<Anchor[]>([])
  const atEnd = useRef(false)
  const jump = useRef<string | null>(null)

  function reveal(id: string) {
    const box = ref.current
    const row = box && rows(box).find((element) => element.dataset.chatMessage === id)
    if (!box || !row) return false
    restore(box, { id, top: Math.max(0, (box.clientHeight - row.offsetHeight) / 2) })
    row.focus({ preventScroll: true })
    return true
  }

  function showMessage(id: string) {
    if (!reveal(id)) jump.current = id
  }

  function measure() {
    const box = ref.current
    if (!box || !started.current || document.visibilityState !== 'visible') return
    const bounds = box.getBoundingClientRect()
    if (bounds.height === 0) return
    const visible: string[] = []
    const anchors: Anchor[] = []
    for (const row of rows(box)) {
      const rect = row.getBoundingClientRect()
      const overlap = Math.min(rect.bottom, bounds.bottom) - Math.max(rect.top, bounds.top)
      const id = row.dataset.chatMessage
      if (!id || overlap <= 0) continue
      anchors.push({ id, top: rect.top - bounds.top })
      if (overlap >= Math.min(rect.height, bounds.height) * 0.6) visible.push(id)
    }
    anchor.current = anchors
    atEnd.current = box.scrollHeight - box.clientHeight - box.scrollTop <= 2
    onVisible(visible)
  }

  useLayoutEffect(() => {
    const box = ref.current
    if (!ready || !box) return
    if (!started.current) {
      const target = rows(box).find((row) => row.dataset.chatMessage === firstUnread)
      if (target) {
        box.scrollTop += target.getBoundingClientRect().top - box.getBoundingClientRect().top
      } else {
        box.scrollTop = box.scrollHeight
      }
      started.current = true
    } else if (jump.current && reveal(jump.current)) {
      jump.current = null
    } else if (atEnd.current) {
      box.scrollTop = box.scrollHeight
    } else {
      const current = new Set(messages.map(({ id }) => id))
      const next = anchor.current.find(({ id }) => current.has(id))
      if (next) restore(box, next)
    }
  }, [messages, ready, firstUnread])

  // Measure after layout, and again whenever the page actually becomes visible.
  useEffect(() => {
    const frame = requestAnimationFrame(measure)
    document.addEventListener('visibilitychange', measure)
    window.addEventListener('resize', measure)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('visibilitychange', measure)
      window.removeEventListener('resize', measure)
    }
  })

  function scroll() {
    const box = ref.current
    if (!box || !started.current) return
    measure()
    if (box.scrollTop <= 2) onPage('older')
    else if (atEnd.current) onPage('newer')
  }

  return { ref, scroll, reveal, showMessage }
}
