import type { DOMAttributes } from 'react'
import { useRef } from 'react'

type Gesture = { id: number; x: number; y: number }
type Handlers = Pick<
  DOMAttributes<HTMLDivElement>,
  'onPointerDown' | 'onPointerUp' | 'onPointerCancel' | 'onClickCapture'
>

export function usePhotoSwipe(enabled: boolean, move: (step: number) => void): Handlers {
  const start = useRef<Gesture | null>(null)
  const ignoreClick = useRef(false)

  return {
    onPointerDown(event) {
      if (!event.isPrimary) return
      ignoreClick.current = false
      start.current = null
      if (!enabled || event.pointerType !== 'touch') return
      if (
        event.target instanceof Element &&
        event.target.closest('dialog') !== event.currentTarget.closest('dialog')
      )
        return
      start.current = { id: event.pointerId, x: event.clientX, y: event.clientY }
    },
    onPointerUp(event) {
      const gesture = start.current
      if (!gesture || event.pointerId !== gesture.id) return
      start.current = null
      const dx = event.clientX - gesture.x
      const dy = event.clientY - gesture.y
      if (Math.abs(dx) < 38 || Math.abs(dx) < Math.abs(dy) * 1.25) return
      ignoreClick.current = true
      move(dx < 0 ? 1 : -1)
    },
    onPointerCancel(event) {
      if (start.current?.id === event.pointerId) start.current = null
    },
    onClickCapture(event) {
      if (!ignoreClick.current || event.detail === 0) return
      ignoreClick.current = false
      event.preventDefault()
      event.stopPropagation()
    },
  }
}
