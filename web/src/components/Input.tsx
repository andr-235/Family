import type { ComponentProps } from 'react'
import './Input.css'

type Props = ComponentProps<'input'> & {
  id: string
  label: string
}

export function Input({ id, label, className, ...props }: Props) {
  return (
    <>
      <label className="sr-only" htmlFor={id}>
        {label}
      </label>
      <input {...props} id={id} className={className ? `input ${className}` : 'input'} />
    </>
  )
}
