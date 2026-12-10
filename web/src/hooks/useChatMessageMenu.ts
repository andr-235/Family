import { useEffect, useRef, type PointerEvent } from 'react'

export function useChatMessageMenu() {
  const panel = useRef<HTMLDetailsElement>(null)
  const trigger = useRef<HTMLElement>(null)
  const hold = useRef<{ timer: number; x: number; y: number } | null>(null)

  function cancelHold() {
    if (hold.current) window.clearTimeout(hold.current.timer)
    hold.current = null
  }

  useEffect(() => cancelHold, [])

  function open() {
    cancelHold()
    if (!panel.current) return
    panel.current.open = true
    trigger.current?.focus({ preventScroll: true })
  }

  function close() {
    if (panel.current) panel.current.open = false
    trigger.current?.focus({ preventScroll: true })
  }

  const gesture = {
    onPointerDown: (event: PointerEvent<HTMLElement>) => {
      if (event.pointerType !== 'touch' || !event.isPrimary) return
      cancelHold()
      hold.current = { timer: window.setTimeout(open, 480), x: event.clientX, y: event.clientY }
    },
    onPointerMove: (event: PointerEvent<HTMLElement>) => {
      const start = hold.current
      if (start && Math.hypot(event.clientX - start.x, event.clientY - start.y) > 10) {
        cancelHold()
      }
    },
    onPointerUp: cancelHold,
    onPointerCancel: cancelHold,
    onPointerLeave: cancelHold,
  }

  return { panel, trigger, open, close, gesture }
}
