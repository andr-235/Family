import type { ComponentProps } from 'react'
import './Button.css'

type Props = ComponentProps<'button'> & {
  variant?: 'gradient' | 'plain'
}

export function Button({ type = 'button', variant = 'gradient', className, ...props }: Props) {
  const buttonClass = [variant === 'gradient' ? 'button-gradient' : null, className]
    .filter(Boolean)
    .join(' ')

  return <button {...props} type={type} className={buttonClass} />
}
