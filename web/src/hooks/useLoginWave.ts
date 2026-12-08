import { useReducedMotion } from 'motion/react'
import { useEffect, useRef } from 'react'

const restingWave = 'M0 0h480v14c-68 25-63 81-129 87-48 5-59-6-111 9C126 148 79 73 0 73Z'
function waveAt(time: number) {
  const offset = (x: number) => Math.tanh(time * 2) * (
    8 * Math.sin(x / 88 - time * 1.55) + 3 * Math.sin(x / 59 + time * 0.93)
  )
  const y = (x: number, base: number) => (base + offset(x)).toFixed(2)

  return [
    `M0 0H480V${y(480, 14)}`,
    `C412 ${y(412, 39)} 417 ${y(417, 95)} 351 ${y(351, 101)}`,
    `C303 ${y(303, 106)} 292 ${y(292, 95)} 240 ${y(240, 110)}`,
    `C126 ${y(126, 148)} 79 ${y(79, 73)} 0 ${y(0, 73)}Z`,
  ].join(' ')
}

export function useLoginWave() {
  const reduceMotion = useReducedMotion()
  const wave = useRef<SVGPathElement>(null)

  useEffect(() => {
    const path = wave.current
    if (!path || reduceMotion) return

    let frame = 0
    const start = performance.now()
    const draw = (now: number) => {
      path.setAttribute('d', waveAt(Math.max(0, now - start) / 1000))
      frame = requestAnimationFrame(draw)
    }

    frame = requestAnimationFrame(draw)
    return () => {
      cancelAnimationFrame(frame)
      path.setAttribute('d', restingWave)
    }
  }, [reduceMotion])

  return { ref: wave, d: restingWave }
}
