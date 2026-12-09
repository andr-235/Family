import type { ReactNode } from 'react'
import './PageHeader.css'

type Props = {
  title: string
  leading?: ReactNode
  trailing?: ReactNode
}

export function PageHeader({ title, leading, trailing }: Props) {
  return (
    <header className="page-header">
      {leading}
      <h1>{title}</h1>
      {trailing}
    </header>
  )
}
